"""The brain API's body, minus a transport -- `plans/pb2-contact-memory/
plan.md` Stage 4. Four plain functions mirror `plans/body-layer/plan.md`
§3.3's `get_contacts`/`describe_contact`/`get_contact_history`/
`find_contact` signatures and each contact-facing one returns that plan's
`{facts, summary, phrasing_hints}` triple (§3.4). BL-5 adds a transport over
this module; it does not rewrite it.

**What `facts` may and may not contain.** `facts` carries only what BL-2
actually knows about a `belief.contacts.Contact`: its id, its last perceived
classification, its `belief.decay.Certainty`, how long ago it was last
observed, its last *implied* (belief-derived, not ground-truth) position,
which source(s) contributed to it, and its attention state (BL-2 Stage 4
added the bare mark; BL-4 makes `facts.attention` the *effective* value --
direct mark folded with area membership via `belief.attention.
effective_attention` -- and `facts.attention_source` distinguishes a direct
mark from an area-derived one). §3.4's full response shape also has
`position.confidence`,
`semantic` (world-model place references), a clock-bearing `relative_now`,
and `motion_when_seen` -- BL-3 (`plans/bl3-world-enrichment/plan.md`) adds
all four, but only when the optional `enrichment: belief.enrichment.
EnrichmentContext | None` parameter every contact-facing function below
takes is actually supplied; `None` (the default) leaves `facts` in exactly
BL-2's original shape, so existing callers are unaffected. Those keys are
**absent from the dict entirely, not present with a null value** when
enrichment is unavailable or a given fact has none to report -- a consumer
must be able to tell "BL-2/BL-3 doesn't know this yet" from "checked and
found nothing," and a present-but-null key collapses that distinction. The
same absent-not-empty rule is why `phrasing_hints` never carries an
`urgency` key here: urgency is a threat-assessment judgment this module has
no basis to compute (BL-6, per `plans/bl4-attention-events/plan.md`'s
"Narrows BL-6" second-order-effect note -- attention is not threat).

**Identity invariant.** Every function here reads only `Contact` fields,
which are themselves derived exclusively from `belief.percept.Percept`
(see `percept.py`/`contacts.py`'s own module docstrings) -- never
`Observation`'s DCS ground-truth position field or a DCS object id.
`position` below is `Contact.last_position`, the percept-implied position
from `perception.association_over_time.implied_position` at record time,
not a ground-truth coordinate.

**`summary`.** Per the plan's Decision 3 (user-confirmed), a minimal
one-line human-readable string per contact, built from `classification_raw`
and the `certainty` ladder. Real templating (structured wording rules,
per-attribute phrasing) is `plans/body-layer/plan.md` §6 BL-5a's job; this
is deliberately plain enough that it cannot be mistaken for that.

**`set_attention`/`get_stats`.** Not part of §3.3's four read tools, but
`belief.console`'s Stage 4 task constraint is that it "owns no belief logic
itself, just parses commands and formats `tools.py`'s output" -- so the
`stats` console command's actual counting lives here, in the same
plain-function shape as the four §3.3 tools, rather than in the console's
command dispatch. `set_attention` *is* named directly in §3.3 (BL-4, `plans/
bl4-attention-events/plan.md`) -- it replaces BL-2 Stage 4's `watch_contact`/
`unwatch_contact` with the general four-level form; `console.py`'s `watch`/
`unwatch` commands now call it with `level="watch"`/`"normal"` rather than
having their own tool functions, so existing console output is unchanged.

**`watch_area`/`unwatch_area`/`list_areas`, `get_attention_state`,
`list_events`/`acknowledge_event`.** BL-4's remaining additions. `watch_area`/
`unwatch_area` mirror `set_attention`'s console-facing shape but for
`belief.attention.AttentionArea` registration rather than a single contact's
direct mark; `list_areas` is not one of §3.3's named tools (same "console
needs it, so it lives here, not in console.py" reasoning as `stats`).
`list_events`/`acknowledge_event` are BL-4's event-queue mechanism this
stage builds in full -- BL-5 only adds the transport and the `{facts,
summary, phrasing_hints}` wrapping around them (plan's Q2 decision).

**`scan_area`/`get_task_status`/`cancel_task`.** BL-6 (`plans/
bl6-commands-inspect-adapt/plan.md`), §3.3's tool-set freeze point.
`watch_contact_task` (`plans/watch-as-standing-mode/plan.md`) joins
`scan_area` as this freeze point's second composing function -- not a new
named tool itself (`belief.crew_console`'s F10 "Watch" items are the only
caller), it exists so a watch, like a scan, is something `cancel_task` can
find and end rather than a bare `set_attention` call with nothing behind
it to cancel.
`scan_area` composes two existing pieces of machinery rather than adding
new belief logic: it registers a `"watch"`-level `belief.attention.
AttentionArea` (exactly `watch_area`'s own call into `store.add_area`) and,
over the same area, a `belief.tasks.PendingIntent` (`belief.tasks.
TaskStore.create`) -- the same "one command, two existing registries"
pattern `watch_area` itself already established for areas alone. **This
function stays pure/DCS-I/O free**, per the project's hard testability
requirement -- it never triggers a real Petrovich search; that live
trigger is `crew_console.py`'s `scan-area` handler's job (wire the
live effect one layer up, not inside `tools.py`). Every description below must therefore be read
together with the tool registry's (`tool_api.py`) explicit caveat: this
tool asks Petrovich to search and reports whether something relevant was
subsequently observed in the named area -- it never aims him at a bearing,
and a `"failed"` outcome from `get_task_status` never means "confirmed
empty" (see `belief.tasks`'s own module docstring for the full epistemic
caveat, and the plan's "Risks & Unknowns" for why this is a *harder* gap
than an earlier design's). `cancel_task` also removes the `AttentionArea`
`scan_area` registered (the plan's Decision 3, user-resolved 2026-09-11):
cancelling a scan stops watching that area entirely, not just its own
success/timeout bookkeeping."""

from __future__ import annotations

import math
from dataclasses import asdict
from typing import Literal, TypedDict

from belief.area_picture import area_to_speak
from belief.attention import (
    Attention,
    AttentionArea,
    RelativeSector,
    Sector,
    effective_attention,
)
from belief.cardinality import UNKNOWN
from belief.contacts import Contact, ContactStore
from belief.decay import (
    Certainty,
    cardinality_confidence_at,
    certainty_of,
    classification_confidence_at,
    motion_confidence_at,
    position_confidence,
)
from belief.enrichment import (
    EnrichmentContext,
    SemanticFact,
    motion_when_seen,
    relative_geometry,
    semantic_facts_for,
    terrain_divide_qualifier,
)
from belief.events import Event
from belief.group_view import CollapseDepth, CollapseNode, collapse
from belief.mission_phase import MissionPhaseTracker, mission_phase_relevance
from belief.tasks import PendingIntent, TaskKind, TaskStore
from perception.geometry import GeoPosition
from perception.source import OwnshipState
from query.search import PlaceMatch, find_place_by_name

#: `scan_area`'s default deadline, in sim-seconds -- BL-6 (`plans/
#: bl6-commands-inspect-adapt/plan.md`'s Risks & Unknowns: "still a
#: placeholder needing live-sortie calibration," same status the plan's
#: original design carried). Long enough to cover one un-aimed `SRCH FWD`
#: sweep plus a real detection's association latency, short enough that a
#: console operator gets a `"failed"` answer within one sitting rather than
#: waiting indefinitely.
DEFAULT_SCAN_DEADLINE_S: float = 60.0

#: `phrasing_hints.certainty`'s vocabulary -- deliberately distinct wording
#: from the internal `belief.decay.Certainty` ladder (`"observed"` etc.),
#: since `phrasing_hints` is what a wording layer reads, not the belief
#: state itself. Kept as a small fixed mapping rather than reusing the
#: ladder's own strings verbatim, per §3.4's own example
#: (`phrasing_hints: {certainty: remembered}` for a `"tracked"`/`"estimated"`
#: contact, not the raw enum word).
_PHRASING_CERTAINTY: dict[Certainty, str] = {
    "observed": "current",
    "tracked": "recent",
    "estimated": "remembered",
    "lost": "lost",
}


class ContactResult(TypedDict):
    """The §3.4 `{facts, summary, phrasing_hints}` triple, returned by every
    contact-facing tool below (`get_contacts`'s list elements,
    `describe_contact`, `find_contact`'s list elements)."""

    facts: dict[str, object]
    summary: str
    phrasing_hints: dict[str, object]


class ToolResult(TypedDict):
    """The same `{facts, summary, phrasing_hints}` triple as `ContactResult`
    (§3.4), for BL-5's three new tools whose subject isn't a single
    contact: `find_place`'s per-match results, `describe_our_position`,
    `get_situation`. Kept as a separate TypedDict rather than reusing
    `ContactResult` so a reader isn't misled into thinking these results
    carry contact-shaped `facts`."""

    facts: dict[str, object]
    summary: str
    phrasing_hints: dict[str, object]


ContactFilter = Literal["all", "visible", "watched"]


def _find_contact(store: ContactStore, contact_id: str) -> Contact | None:
    for contact in store.contacts:
        if contact.id == contact_id:
            return contact
    return None


def _classification_facts(contact: Contact, now_sim: float) -> dict[str, object]:
    """`facts.classification`'s shape, moved *toward* `plans/body-layer/
    plan.md` §3.4's specified `{value, confidence}` (this stage adds
    `level` too, since the lattice level is exactly what makes the
    `CONTACT_CLASSIFICATION_CHANGED` transition legible) -- reads
    `Contact.classification` (the folded best claim), not
    `last_class_raw` (`plans/classification-refinement/plan.md`'s design
    section: "everything user-facing ... reads `Contact.classification`
    instead"). `confidence` is read through `belief.decay.
    classification_confidence_at`, not `classification.confidence` raw --
    the design section's "confidence is free to fall" invariant, decaying
    over `IDENTITY_HALF_LIFE_S` since the claim's `established_sim`. `level`
    is read straight off the held claim -- it never decays, by design."""
    classification = contact.classification
    return {
        "value": classification.value,
        "level": classification.level.name.lower(),
        "confidence": classification_confidence_at(contact, now_sim),
    }


def _cardinality_facts(contact: Contact, now_sim: float) -> dict[str, object] | None:
    """`facts.cardinality`'s shape (`plans/group-contact-model/plan.md`
    Stage 4a) -- `_classification_facts`'s sibling, `{lo, hi, confidence}`
    read off `Contact.cardinality` the same way that function reads
    `Contact.classification`: `confidence` through `belief.decay.
    cardinality_confidence_at` (decaying), `lo`/`hi` straight off the held
    claim (sticky, never decay -- mirrors `classification.level`). No
    `bucket_name` key: a folded interval (an intersection or a contradiction
    hull) need not match any one named `belief.cardinality.CountBucket`, so
    a name isn't always derivable, and `lo`/`hi` alone already say everything
    a consumer needs.

    Returns `None` -- omitted from `facts` entirely by the caller, per this
    module's documented absent-not-null convention -- when the held claim is
    still the cardinality lattice's root, `belief.cardinality.UNKNOWN`
    (0, inf): "no cardinality claim at all," the same reading `cardinality.
    py`'s own docstring gives that interval. Every contact is seeded with a
    real claim at founding (`OP_1UNIT` when its founding percept carries no
    count evidence -- see `Contact.cardinality`'s own docstring), so this is
    reachable only via a contradiction hull wide enough to span everything,
    not the common case."""
    cardinality = contact.cardinality
    if cardinality.lo == UNKNOWN.lo and cardinality.hi == UNKNOWN.hi:
        return None
    return {
        "lo": cardinality.lo,
        "hi": cardinality.hi,
        "confidence": cardinality_confidence_at(contact, now_sim),
    }


def _motion_facts(contact: Contact, now_sim: float) -> dict[str, object] | None:
    """`facts.motion`'s shape (`plans/movement-detection/plan.md` Stage 4)
    -- `_cardinality_facts`'s sibling: `{state, confidence}` read off
    `Contact.motion` the same way that function reads `Contact.cardinality`,
    `confidence` through `belief.decay.motion_confidence_at` (decaying),
    `state` straight off the held claim (sticky, never decays). Returns
    `None` -- omitted from `facts` entirely, this module's documented
    absent-not-null convention -- whenever `Contact.motion` is itself `None`
    (never observed for movement at all; see `belief.motion`'s module
    docstring for why that is a real, common, honest state rather than an
    edge case to work around)."""
    if contact.motion is None:
        return None
    return {
        "state": contact.motion.state,
        "confidence": motion_confidence_at(contact, now_sim),
    }


def _collapse_node_to_dict(node: CollapseNode) -> dict[str, object]:
    """`CollapseNode` -> a plain JSON-shaped dict, this module's own
    absent-not-null convention applied recursively: `children`/
    `contact_id`+`position`+`radius_m`/`confidence` are omitted entirely
    rather than present as `null`/`[]` when `node` does not carry them
    (every rung except `CollapseDepth.CONTACT` leaves `contact_id`/`x`/`z`/
    `radius_m`/`confidence` unset -- see `belief.group_view.CollapseNode`'s
    own docstring)."""
    out: dict[str, object] = {
        "label": node.label,
        "level": node.level.name.lower(),
        "contacts": node.contacts,
        "units_lo": node.units_lo,
        "units_hi": node.units_hi,
    }
    if node.children:
        out["children"] = [_collapse_node_to_dict(child) for child in node.children]
    if node.contact_id is not None:
        out["contact_id"] = node.contact_id
        out["position"] = {"x": node.x, "z": node.z}
        out["radius_m"] = node.radius_m
    if node.confidence is not None:
        out["confidence"] = node.confidence
    return out


def _group_facts(
    contact: Contact, store: ContactStore, now_sim: float
) -> dict[str, object] | None:
    """`facts.group`'s shape (`plans/group-reporting/plan.md` Stage 2,
    `plans/group-collapse/plan.md` Stage 2) -- `_cardinality_facts`/
    `_motion_facts`'s sibling: `None` (omitted from `facts` entirely, this
    module's documented absent-not-null convention) whenever `contact`
    belongs to no `belief.groups.Group`.

    `tree` is `plans/group-collapse/plan.md` Stage 2's addition: a shallow
    (`CollapseDepth.SUBCLASS`) `belief.group_view.collapse`, inspectable
    through `console.py`'s `show <id>` (the `BL-W36` Stage 2 inspection
    seam) -- `collapse` is cheap (that plan's own measurement), but the
    gate below is still the *same* cost-pruning discipline every other
    caller of this module applies, not a special case for this one key.
    Absent-not-null like every other key here: omitted whenever no member
    is currently observable, per Decision 6/6a of that plan -- the gate
    decides *whether* `collapse` runs at all (cost pruning), never *what*
    it returns (content filtering, explicitly rejected by the user); a
    remembered member stays in the tree once the gate passes. Reuses
    `ContactStore.callout_observable` (**any** member, not all, same as
    `belief.callouts.CalloutScheduler.tick`'s own group loop) -- nothing
    new is written for this gate."""
    group = store.group_for_contact(contact.id)
    if group is None:
        return None
    facts: dict[str, object] = {
        "group_id": group.id,
        "member_contact_ids": sorted(group.member_contact_ids),
        "member_count": len(group.member_contact_ids),
    }
    any_observable = any(
        (member := store.contact(member_id)) is not None
        and store.callout_observable(member, now_sim)
        for member_id in group.member_contact_ids
    )
    if any_observable:
        node = collapse(store, group, CollapseDepth.SUBCLASS, now_sim)
        facts["tree"] = _collapse_node_to_dict(node)
    return facts


def _contact_facts(
    contact: Contact,
    now_sim: float,
    store: ContactStore,
    attention_level: Attention,
    attention_area_id: str | None,
    enrichment: EnrichmentContext | None = None,
) -> dict[str, object]:
    certainty = certainty_of(contact, now_sim)
    facts: dict[str, object] = {
        "id": contact.id,
        "classification": _classification_facts(contact, now_sim),
        "certainty": certainty,
        "visible": certainty == "observed",
        "last_seen_ago_s": round(max(0.0, now_sim - contact.last_seen_sim), 1),
        "position": {
            "dcs": {"x": contact.last_position.x, "z": contact.last_position.z}
        },
        "sources": sorted({span.source for span in contact.sighting_spans}),
        "attention": attention_level,
    }
    if attention_area_id is not None:
        facts["attention_source"] = f"area:{attention_area_id}"
    elif contact.attention_source is not None:
        facts["attention_source"] = contact.attention_source
    cardinality_facts = _cardinality_facts(contact, now_sim)
    if cardinality_facts is not None:
        facts["cardinality"] = cardinality_facts
    motion_facts = _motion_facts(contact, now_sim)
    if motion_facts is not None:
        facts["motion"] = motion_facts
    group_facts = _group_facts(contact, store, now_sim)
    if group_facts is not None:
        facts["group"] = group_facts
    if enrichment is not None:
        _add_enrichment_facts(facts, contact, now_sim, store, enrichment)
    return facts


def _add_enrichment_facts(
    facts: dict[str, object],
    contact: Contact,
    now_sim: float,
    store: ContactStore,
    enrichment: EnrichmentContext,
) -> None:
    """BL-3's addition to `facts` -- `plans/bl3-world-enrichment/plan.md`.
    Mutates `facts` in place (the `position` dict already built by
    `_contact_facts` above gains a `confidence` key; `semantic`/
    `relative_now`/`motion_when_seen` are new top-level keys, the last one
    omitted entirely rather than `None` when `belief.enrichment.
    motion_when_seen` has too little history to derive a direction).

    **`terrain_qualifier` (`plans/terrain-feature-probing/plan.md` Revision
    3, Decision 1/2/5) is computed here too, uncached, right beside
    `relative_now`** -- both are ownship-relative and must be recomputed
    every call, never read from `WorldEnrichmentCache` (which keys only on
    `Contact.last_position`, not on where ownship itself currently is).
    Omitted from `facts` entirely (not `None`) when `terrain_divide_
    qualifier` returns `None` -- the same absent-not-null convention as
    `motion_when_seen` above."""
    position_conf = position_confidence(contact, now_sim)
    position_dict = facts["position"]
    assert isinstance(position_dict, dict)
    position_dict["confidence"] = position_conf

    world_position, semantic_facts = enrichment.cache.get_or_compute(
        enrichment.conn, enrichment.theatre, store, contact, now_sim
    )
    facts["semantic"] = [asdict(fact) for fact in semantic_facts]
    facts["relative_now"] = relative_geometry(enrichment.ownship, world_position)

    # BL-B12 (`plans/bl-b12-iff/plan.md` Stage 6): the verdict and the area
    # word ride the same facts every report reads; absent when there is
    # nothing to say -- never "unknown".
    iff = enrichment.iff_facts.get(contact.id)
    if iff is not None:
        facts["iff"] = dict(iff)
    area = area_to_speak(
        enrichment.area_picture,
        contact.position.x,
        contact.position.z,
        enrichment.ownship.x,
        enrichment.ownship.z,
    )
    if area is not None:
        facts["area"] = area

    terrain_qualifier = terrain_divide_qualifier(
        enrichment.conn, enrichment.theatre, enrichment.ownship, world_position
    )
    if terrain_qualifier is not None:
        facts["terrain_qualifier"] = terrain_qualifier

    motion = motion_when_seen(store, contact)
    if motion is not None:
        facts["motion_when_seen"] = motion


def _format_range_km(range_m: float) -> str:
    """`range_m`, formatted for `_contact_summary`'s appended fragment --
    1 decimal place of kilometres (e.g. `"3.0 km"`, `"0.4 km"`). No existing
    km-rounding helper exists elsewhere in the codebase to reuse (checked
    `naked_eye_source.py`'s `_quantise_range_m`, a classification-bucket
    helper, not a display formatter)."""
    return f"{range_m / 1000:.1f} km"


def _contact_summary(
    contact: Contact,
    now_sim: float,
    attention_level: Attention,
    relative_now: dict[str, object] | None = None,
) -> str:
    certainty = certainty_of(contact, now_sim)
    if certainty == "observed":
        recency = "currently visible"
    else:
        ago_s = max(0.0, now_sim - contact.last_seen_sim)
        recency = f"last seen {ago_s:.0f}s ago"
    classification_value = contact.classification.value or "unknown"
    summary = f"{classification_value}, {certainty}, {recency}."
    if attention_level == "watch":
        summary += " Being watched."
    elif attention_level == "priority":
        summary += " Priority attention."
    if relative_now is not None:
        clock_position = relative_now["clock_position"]
        range_m = relative_now["range_m"]
        assert isinstance(range_m, float)
        summary = summary.rstrip(".")
        summary += f", {clock_position} o'clock, {_format_range_km(range_m)}."
    return summary


def _contact_phrasing_hints(contact: Contact, now_sim: float) -> dict[str, object]:
    certainty = certainty_of(contact, now_sim)
    return {"certainty": _PHRASING_CERTAINTY[certainty]}


def _contact_result(
    contact: Contact,
    now_sim: float,
    store: ContactStore,
    enrichment: EnrichmentContext | None = None,
) -> ContactResult:
    attention_level, attention_area_id = effective_attention(
        contact.attention, contact.last_position, store.areas
    )
    facts = _contact_facts(
        contact, now_sim, store, attention_level, attention_area_id, enrichment
    )
    relative_now = facts.get("relative_now")
    assert relative_now is None or isinstance(relative_now, dict)
    return ContactResult(
        facts=facts,
        summary=_contact_summary(contact, now_sim, attention_level, relative_now),
        phrasing_hints=_contact_phrasing_hints(contact, now_sim),
    )


def get_contacts(
    store: ContactStore,
    now_sim: float,
    filter: ContactFilter | None = None,
    enrichment: EnrichmentContext | None = None,
    limit: int | None = None,
) -> list[ContactResult]:
    """List current contacts, most-recently-seen first. `filter` is
    deliberately minimal -- `"visible"` (currently `certainty == "observed"`)
    and `"watched"` are the only two with real machinery; §3.3's
    `"threats"`/`"near_aircraft"` still need threat assessment (BL-6), so
    they are not offered rather than faked. `"watched"` (BL-4) is now
    `effective_attention in ("watch", "priority")` -- a contact inside a
    watched/priority `AttentionArea` shows up here even with an unmarked
    direct attention, matching what `facts.attention` reports for it via
    `describe_contact`. `enrichment` (BL-3, optional) is threaded into every
    returned result the same way.

    `limit` (`plans/brain-tool-calls/performance-review.md`'s required
    fix) truncates the already-sorted contact list *before* enrichment,
    not after -- so a caller that only displays a handful (BR-2's brain-tool
    adapters, `BRAIN_TOOL_LIST_CAP`) does not pay `_add_enrichment_facts`'s
    per-contact world-model cost for every contact this call would have
    enriched and then discarded. `None` (the default) enriches every
    admitted contact exactly as before -- every existing caller
    (`report_all`, the phrasebook `report`/`watch` loops, this module's own
    tests) is unaffected byte-for-byte."""
    contacts = store.contacts
    if filter == "visible":
        contacts = [c for c in contacts if certainty_of(c, now_sim) == "observed"]
    elif filter == "watched":
        contacts = [
            c
            for c in contacts
            if effective_attention(c.attention, c.last_position, store.areas)[0]
            in ("watch", "priority")
        ]
    contacts = sorted(contacts, key=lambda c: c.last_seen_sim, reverse=True)
    if limit is not None:
        contacts = contacts[:limit]
    return [
        _contact_result(contact, now_sim, store, enrichment) for contact in contacts
    ]


def describe_contact(
    store: ContactStore,
    contact_id: str,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
) -> ContactResult | None:
    """Everything BL-2/BL-3 knows about one contact, or `None` if
    `contact_id` does not exist -- callers must not invent a contact for an
    unknown id. `enrichment` (BL-3, optional) adds `position.confidence`,
    `semantic`, `relative_now`, and (where derivable) `motion_when_seen` to
    `facts`; omitted, this is byte-for-byte BL-2's original behavior."""
    contact = _find_contact(store, contact_id)
    if contact is None:
        return None
    return _contact_result(contact, now_sim, store, enrichment)


def get_contact_history(
    store: ContactStore, contact_id: str
) -> list[dict[str, object]]:
    """The contact's sighting-span/event history, oldest first: each
    contiguous span during which one source continuously contributed
    observations (`belief.contacts.SightingSpan`), interleaved with the
    lifecycle events `ContactStore.tick` has materialised for it
    (`belief.events.Event`). Returns an empty list for an unknown
    `contact_id` -- no separate `None` case, since "no history" and
    "unknown contact" are indistinguishable from the caller's point of view
    without also calling `describe_contact`."""
    contact = _find_contact(store, contact_id)
    if contact is None:
        return []
    entries: list[dict[str, object]] = []
    for span in contact.sighting_spans:
        entries.append(
            {
                "type": "sighting",
                "source": span.source,
                "start_sim": span.start_sim,
                "end_sim": span.end_sim,
            }
        )
    for event in store.events:
        if event.contact_id == contact_id:
            entries.append(
                {
                    "type": "event",
                    "kind": event.kind,
                    "t_sim": event.t_sim,
                    "certainty": event.certainty,
                }
            )

    def _sort_key(entry: dict[str, object]) -> float:
        value = entry.get("start_sim", entry.get("t_sim", 0.0))
        assert isinstance(value, float)
        return value

    entries.sort(key=_sort_key)
    return entries


def find_contact(
    store: ContactStore,
    text: str,
    now_sim: float,
    enrichment: EnrichmentContext | None = None,
    limit: int | None = None,
) -> list[ContactResult]:
    """Text search over contacts' *perceived* classification -- never a
    truth field. Searches the held best claim (`Contact.classification.
    value`), not `last_class_raw` (`plans/classification-refinement/
    plan.md`'s design section: everything user-facing reads `classification`
    instead), so a contact refined to `"T-72"` is still found by `"T-72"`
    even if the most recent contributing percept was a coarser re-sighting.
    Case-insensitive substring match; empty/whitespace-only `text` matches
    nothing rather than returning every contact; a contact whose
    classification is still unresolved (`value is None`) never matches.
    Most-recently-seen first, mirroring `get_contacts`. `enrichment` (BL-3,
    optional, not named in the plan's explicit function list but threaded
    here too for consistency with `get_contacts`/`describe_contact` -- both
    build the same `ContactResult` via `_contact_result`, so leaving this
    one unenriched would be a surprising, undocumented gap) is threaded
    into every returned result the same way. `limit` is `get_contacts`'s
    own pre-enrichment truncation (see its docstring) -- applied after this
    sort, before any contact is enriched."""
    needle = text.strip().lower()
    if not needle:
        return []
    matches = [
        c
        for c in store.contacts
        if c.classification.value is not None
        and needle in c.classification.value.lower()
    ]
    matches.sort(key=lambda c: c.last_seen_sim, reverse=True)
    if limit is not None:
        matches = matches[:limit]
    return [_contact_result(contact, now_sim, store, enrichment) for contact in matches]


def set_attention(
    store: ContactStore, contact_id: str, level: Attention, source: str = "console"
) -> bool:
    """Mark a contact's *direct* attention (BL-4, `plans/
    bl4-attention-events/plan.md`'s §3.3 `set_attention` signature) --
    replaces BL-2 Stage 4's `watch_contact`/`unwatch_contact` with the
    general four-level form. `level == "normal"` clears `attention_source`
    to `None` (the neutral default carries no source, matching
    `unwatch_contact`'s old behavior exactly); every other level records
    `source`. Returns whether `contact_id` was found. Note this sets the
    contact's own *direct* mark only -- `facts.attention`/`get_contacts`'s
    `"watched"` filter both report the *effective* value (`belief.attention.
    effective_attention`), which an `AttentionArea` can raise above what
    this function alone sets."""
    contact = _find_contact(store, contact_id)
    if contact is None:
        return False
    contact.attention = level
    contact.attention_source = source if level != "normal" else None
    return True


def watch_area(
    store: ContactStore,
    center: GeoPosition,
    radius_m: float | None,
    level: Attention = "watch",
    sector: Sector | None = None,
    source: str = "console",
    relative_sector: RelativeSector | None = None,
) -> AttentionArea:
    """Register a new `belief.attention.AttentionArea` (BL-4). `center` is
    an already-resolved `GeoPosition` -- turning a bearing/range pair (or,
    later, a place name via `find_place`) into that position is the
    caller's job, not this function's (`console.py`'s `watch-area` command
    does the bearing/range resolution via `perception.geometry.
    project_from_bearing_range`; see the plan's "watch_area's place-name
    gap" risk for why `find_place` resolution is explicitly out of scope
    here). Returns the stored `AttentionArea`, including its store-minted
    `id`, so the caller can report it back to the user."""
    return store.add_area(
        center=center,
        radius_m=radius_m,
        level=level,
        source=source,
        sector=sector,
        relative_sector=relative_sector,
    )


def unwatch_area(store: ContactStore, area_id: str) -> bool:
    """Unregister an `AttentionArea`. Returns whether `area_id` was found."""
    return store.remove_area(area_id)


def list_areas(store: ContactStore) -> list[AttentionArea]:
    """Every registered `AttentionArea`, for `console.py`'s `areas`
    command -- not one of §3.3's named tools, same "console needs it, so it
    lives here" reasoning as `get_stats`."""
    return store.areas


def get_attention_state(
    store: ContactStore, contact_id: str
) -> dict[str, object] | None:
    """A contact's direct mark alongside its effective attention (BL-4,
    §3.3) -- `None` if `contact_id` does not exist. `direct_source`/`area_id`
    are omitted (not `None`) when there is no direct source or no area
    contributed the effective value, the same absent-not-empty convention
    as `facts` elsewhere in this module."""
    contact = _find_contact(store, contact_id)
    if contact is None:
        return None
    effective, area_id = effective_attention(
        contact.attention, contact.last_position, store.areas
    )
    state: dict[str, object] = {
        "contact_id": contact.id,
        "direct": contact.attention,
        "effective": effective,
    }
    if contact.attention_source is not None:
        state["direct_source"] = contact.attention_source
    if area_id is not None:
        state["area_id"] = area_id
    return state


def _event_to_dict(event: Event) -> dict[str, object]:
    """One `belief.events.Event` flattened to a plain dict for `list_events`
    -- mirrors `get_contact_history`'s existing event-entry shape (`type`
    omitted here since every element of `list_events`'s result is an event,
    unlike `get_contact_history`'s mixed sighting/event list), extended
    with the id an `acknowledge_event` call needs and the classification/
    attention transition fields when the event's kind populates them."""
    entry: dict[str, object] = {
        "id": event.id,
        "contact_id": event.contact_id,
        "kind": event.kind,
        "t_sim": event.t_sim,
        "certainty": event.certainty,
    }
    if event.previous_classification is not None:
        entry["previous_classification"] = event.previous_classification
    if event.classification is not None:
        entry["classification"] = event.classification
    if event.direction is not None:
        entry["direction"] = event.direction
    if event.previous_attention is not None:
        entry["previous_attention"] = event.previous_attention
    if event.attention is not None:
        entry["attention"] = event.attention
    return entry


def list_events(
    store: ContactStore, unacknowledged_only: bool = True
) -> list[dict[str, object]]:
    """BL-4's event-queue read (`plans/bl4-attention-events/plan.md`'s Q2
    decision -- this milestone builds the full mechanism, BL-5 only wraps
    it). `unacknowledged_only=True` (the default) is `store.
    unacknowledged_events`; `False` returns the complete log, oldest
    first (matching `store.events`'s own emission order)."""
    events = store.unacknowledged_events if unacknowledged_only else store.events
    return [_event_to_dict(event) for event in events]


def acknowledge_event(store: ContactStore, event_id: str) -> bool:
    """Mark one event acknowledged. Returns whether `event_id` was found."""
    return store.acknowledge_event(event_id)


def _estimated_units_lower_bound(store: ContactStore) -> int:
    """The honest floor on total unit count (`plans/group-contact-model/
    plan.md` Stage 4b, Sec 6) -- sum of every contact's own cardinality
    floor (`Contact.cardinality.lo`). Deliberately a lower bound, not a
    point estimate: summing `.hi` is not meaningful when any contact holds
    `OP_MORETHAN15UNITS` (`hi == math.inf`), and reporting a floor rather
    than a guessed midpoint matches this stage's hedged-register posture
    (`belief.speech`'s Stage 4b vocabulary) -- "at least this many units,"
    never a fabricated precise total."""
    return sum(contact.cardinality.lo for contact in store.contacts)


def get_stats(store: ContactStore) -> dict[str, int]:
    """Observation/contact/event counts -- for measuring stream volume
    live, per the plan's Stage 4 acceptance and the PB-1.5 backlog note on
    needing this for calibration (`plans/pb2-contact-memory/plan.md`'s Risks
    & Unknowns, "Observation volume under `every_poll`"). `estimated_units`
    (Stage 4b) is a separate figure from `contacts`: `contacts` counts
    distinct tracked *records*, `estimated_units` is the honest floor on how
    many units those records represent (`_estimated_units_lower_bound`) --
    not the same number, both useful side by side."""
    return {
        "observations": len(store.observations),
        "contacts": len(store.contacts),
        "events": len(store.events),
        "estimated_units": _estimated_units_lower_bound(store),
    }


def find_place(enrichment: EnrichmentContext, text: str) -> list[ToolResult]:
    """`plans/bl5-tool-api/plan.md`'s net-new name->position tool --
    wraps world-model's `query.search.find_place_by_name` (the world-model
    in-process seam, same seam `belief.enrichment` already uses via
    `query.describe.describe_position`) in the `{facts, summary,
    phrasing_hints}` triple every other tool in this module returns.
    Deliberately naive substring matching, same caveat as `find_place_by_
    name`'s own docstring: "the LZ" or "the ridge to the west" will not
    resolve here, only names literally close to a stored feature's `name`
    field. `text` shorter than 3 letters once trimmed/folded returns `[]`,
    same minimum-length floor as `find_place_by_name` -- see its
    `_MIN_QUERY_LEN` comment for why."""
    matches = find_place_by_name(enrichment.conn, text)
    return [_place_result(match) for match in matches]


def _place_result(match: PlaceMatch) -> ToolResult:
    facts: dict[str, object] = {
        "name": match.name,
        "kind": match.kind,
        "feature_id": match.feature_id,
        "position": {"dcs": {"x": match.x, "z": match.z}},
        "confidence": match.confidence,
        "provenance": match.provenance,
    }
    summary = f"{match.name} ({match.kind})"
    phrasing_hints: dict[str, object] = {
        "confidence": "exact" if match.confidence >= 1.0 else "approximate"
    }
    return ToolResult(facts=facts, summary=summary, phrasing_hints=phrasing_hints)


def _our_position_summary(
    ownship: OwnshipState, semantic_facts: list[SemanticFact]
) -> str:
    if semantic_facts:
        location = max(semantic_facts, key=lambda fact: fact.confidence).text
    else:
        location = "an unknown location"
    return (
        f"Currently {location}, heading {ownship.heading_true_deg:.0f} deg, "
        f"{ownship.alt_m:.0f}m altitude."
    )


def describe_our_position(enrichment: EnrichmentContext) -> ToolResult:
    """Ownship position + world-model semantic facts (`plans/
    bl5-tool-api/plan.md`'s Decision 3: `enrichment` is required, not
    optional -- there is no smaller "BL-2-shape" fallback this tool can
    degrade to, unlike the contact-facing tools' optional `enrichment`).
    Reuses `belief.enrichment.semantic_facts_for` (the same mapping
    `_add_enrichment_facts` uses for a contact's position) with
    `position_conf=1.0`, since ownship's own telemetry position is ground
    truth, not a belief-derived, decaying estimate -- there is no
    `position_confidence` to fold in here."""
    ownship = enrichment.ownship
    position = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
    semantic_facts = semantic_facts_for(
        enrichment.conn, enrichment.theatre, position, 1.0
    )
    facts: dict[str, object] = {
        "position": {"dcs": {"x": ownship.x, "z": ownship.z}},
        "alt_m": ownship.alt_m,
        "heading_true_deg": ownship.heading_true_deg,
        "semantic": [asdict(fact) for fact in semantic_facts],
    }
    summary = _our_position_summary(ownship, semantic_facts)
    return ToolResult(facts=facts, summary=summary, phrasing_hints={})


def _select_from_tier(
    contacts: list[Contact], mission_phase_tracker: MissionPhaseTracker | None
) -> Contact:
    """Picks one contact from an already-filtered attention tier (BL-7,
    `plans/bl7-mission-phase-relevance/plan.md`). When mission-phase data is
    loaded and there is an active phase, `mission_phase_relevance` (distance
    to that phase's route waypoint, ascending -- closer wins) is the
    tie-break *before* `last_seen_sim`, but only when a relevance value is
    available for every candidate; otherwise this falls back to the
    original `last_seen_sim`-only rule, unchanged from before this
    milestone. Attention rank itself (which tier a contact is even in)
    stays the dominant signal -- this function only orders within one
    already-chosen tier."""
    if mission_phase_tracker is not None:
        phase = mission_phase_tracker.current_phase()
        if phase is not None:
            route = mission_phase_tracker.data.route
            relevances: dict[str, float] = {}
            for contact in contacts:
                relevance = mission_phase_relevance(contact.last_position, phase, route)
                if relevance is None:
                    break
                relevances[contact.id] = relevance
            else:
                return min(
                    contacts,
                    key=lambda contact: (
                        relevances[contact.id],
                        -contact.last_seen_sim,
                    ),
                )
    return max(contacts, key=lambda contact: contact.last_seen_sim)


def _highest_attention_contact(
    store: ContactStore,
    now_sim: float,
    mission_phase_tracker: MissionPhaseTracker | None = None,
) -> Contact | None:
    """Deterministic stand-in for a real relevance score (BL-6 hasn't built
    one yet, per `plans/bl5-tool-api/plan.md`'s Risks & Unknowns):
    `priority` > `watch` > most-recently-observed `visible`, in that order.
    Ties within a tier break per `_select_from_tier` above -- mission-phase
    proximity first (BL-7, when available), `last_seen_sim` otherwise."""
    priority: list[Contact] = []
    watch: list[Contact] = []
    for contact in store.contacts:
        effective, _ = effective_attention(
            contact.attention, contact.last_position, store.areas
        )
        if effective == "priority":
            priority.append(contact)
        elif effective == "watch":
            watch.append(contact)
    if priority:
        return _select_from_tier(priority, mission_phase_tracker)
    if watch:
        return _select_from_tier(watch, mission_phase_tracker)
    visible = [c for c in store.contacts if certainty_of(c, now_sim) == "observed"]
    if visible:
        return _select_from_tier(visible, mission_phase_tracker)
    return None


def get_situation(
    store: ContactStore,
    now_sim: float,
    enrichment: EnrichmentContext,
    mission_phase_tracker: MissionPhaseTracker | None = None,
) -> ToolResult:
    """Aggregate sitrep (`plans/bl5-tool-api/plan.md`): contact counts
    (total/visible/watched), the highest-attention contact (see
    `_highest_attention_contact`), the unacknowledged event count, and
    `describe_our_position`'s own summary line, folded into one `{facts,
    summary, phrasing_hints}` result. `enrichment` is required for the same
    reason as `describe_our_position`'s -- this tool has no meaning without
    ownship/world-model access.

    `facts["estimated_units"]` (`plans/group-contact-model/plan.md` Stage
    4b, Sec 6) is a new top-level key, a sibling of `contact_counts` rather
    than nested inside it -- `contact_counts` keeps its existing
    `{total, visible, watched}` shape and meaning unchanged (record counts,
    not unit counts), verified against the existing exact-dict-equality
    tests before choosing this shape. `summary` is unchanged -- wording
    fixes are out of this stage's scope (settled decision 5).

    `mission_phase_tracker` (BL-7, optional) adds `facts["mission_phase"]`:
    **absent entirely** when no tracker is supplied (no mission data
    loaded -- the same absent-not-empty convention this module already
    uses for `enrichment`-gated facts), present but `None` when a tracker
    is loaded but ownship hasn't reached the first phase's waypoint yet,
    and the active phase's name otherwise -- so a caller can tell "no
    mission data" from "before first phase" instead of both collapsing to
    a missing/null value. The summary line only gets a `"Phase: <name>."`
    fragment appended when a phase is actually active, mirroring
    `unacknowledged_events`'s "only mention it if there's something to
    say" pattern."""
    total = len(store.contacts)
    visible = sum(1 for c in store.contacts if certainty_of(c, now_sim) == "observed")
    watched = sum(
        1
        for c in store.contacts
        if effective_attention(c.attention, c.last_position, store.areas)[0]
        in ("watch", "priority")
    )
    unacknowledged = len(store.unacknowledged_events)
    our_position = describe_our_position(enrichment)

    facts: dict[str, object] = {
        "contact_counts": {"total": total, "visible": visible, "watched": watched},
        "estimated_units": _estimated_units_lower_bound(store),
        "unacknowledged_events": unacknowledged,
        "our_position_summary": our_position["summary"],
    }

    active_phase = None
    if mission_phase_tracker is not None:
        active_phase = mission_phase_tracker.current_phase()
        facts["mission_phase"] = active_phase.name if active_phase is not None else None

    highest = _highest_attention_contact(store, now_sim, mission_phase_tracker)
    summary_parts = [f"{total} contact(s) ({visible} visible, {watched} watched)."]
    if highest is not None:
        highest_result = _contact_result(highest, now_sim, store, enrichment)
        facts["highest_attention_contact"] = highest_result
        summary_parts.append(f"Highest attention: {highest_result['summary']}")
    if unacknowledged:
        summary_parts.append(f"{unacknowledged} unacknowledged event(s).")
    if active_phase is not None:
        summary_parts.append(f"Phase: {active_phase.name}.")
    summary_parts.append(our_position["summary"])

    return ToolResult(facts=facts, summary=" ".join(summary_parts), phrasing_hints={})


def poll_events(store: ContactStore) -> list[dict[str, object]]:
    """`plans/bl5-tool-api/plan.md`'s Decision 4: the exact name §3.3's
    tool list uses for BL-4's already-built unacknowledged-events read
    (`list_events(store, unacknowledged_only=True)`) -- a one-line wrapper,
    not a rewrite. `console.py`'s `events` command keeps calling
    `list_events` directly (unchanged); this is the name the tool registry
    (`tool_api.py`) exposes."""
    return list_events(store, unacknowledged_only=True)


def scan_area(
    store: ContactStore,
    tasks: TaskStore,
    center: GeoPosition,
    radius_m: float | None,
    reason: str,
    now_sim: float,
    deadline_s: float = DEFAULT_SCAN_DEADLINE_S,
    sector: Sector | None = None,
    relative_sector: RelativeSector | None = None,
    relative_clock_hour: int | None = None,
) -> PendingIntent:
    """Ask Petrovich to search, and register what "found something relevant"
    would mean for that ask -- BL-6 (`plans/bl6-commands-inspect-adapt/
    plan.md`). Registers a `"normal"`-level `AttentionArea` (`store.
    add_area`) and a `belief.tasks.PendingIntent` over that same area
    (`tasks.create`), whose `deadline_sim` is `now_sim + deadline_s`.
    `now_sim` -- unlike `watch_area`'s signature -- is required here because
    `PendingIntent.created_sim`/`deadline_sim` are sim-time, never wall
    clock, the same replay-determinism requirement every other `belief.*`
    timestamp in this codebase carries; `center` is an already-resolved
    `GeoPosition`, same division of responsibility as `watch_area`'s own
    docstring (bearing/range resolution is the caller's job, `console.py`'s
    `scan-area` handler).

    **`level="normal"`, not `"watch"`** (`plans/scan-is-not-watch/debug.md`,
    fixing a live defect reported 2026-09-25: a commanded scan was silently
    enrolling every contact it found into the watched-only callout family --
    unprompted `CONTACT_MOTION_CHANGED`/`CONTACT_RANGE_CROSSED`/
    `CONTACT_ENGAGEMENT_CHANGED` reports, per `belief.callouts._WATCHED_
    ONLY_KINDS`'s gate on `belief.attention.effective_attention`). A scan is
    an instruction to *look*, not a deliberate "keep telling me about this"
    mark -- that distinction is `watch_area`'s (default `level="watch"`) to
    make, not this function's. Neither `belief.tasks.TaskStore` (task
    completion checks `area_contains` only, never `.level`) nor `logger.
    _active_gaze` (reads `relative_sector`/`relative_clock_hour`/`sector`
    only, never `.level`) care what level a `scan_area`-registered
    `AttentionArea` carries, so this is a pure narrowing with no effect on
    scan task success or gaze steering -- `watch_contact`/`watch_area`/
    `watch nearest`/`follow` are untouched, since none of them go through
    this function.

    **Does not trigger a live search.** This function is pure/DCS-I/O free
    (see this module's own docstring) -- the console command handler that
    calls this is also responsible for the live effector call, wrapped in
    its own failure handling, so a failed live trigger never prevents the
    belief-state task from being registered. Returns the stored
    `PendingIntent`, including its store-minted `id`, so the caller can
    report it back."""
    area = store.add_area(
        center=center,
        radius_m=radius_m,
        level="normal",
        source="scan_area",
        sector=sector,
        relative_sector=relative_sector,
        relative_clock_hour=relative_clock_hour,
    )
    kind: TaskKind = "scan_area"
    return tasks.create(
        kind=kind,
        area=area,
        created_sim=now_sim,
        deadline_sim=now_sim + deadline_s,
        reason=reason,
    )


def get_task_status(tasks: TaskStore, task_id: str) -> PendingIntent | None:
    """A `scan_area` (or any future task kind's) current status, or `None`
    if `task_id` does not exist. **`"failed"` never means "confirmed
    empty"** -- see `belief.tasks`'s module docstring for the full epistemic
    caveat this function's result must be read with; a future wording layer
    must not upgrade a timeout into a stronger claim than the task's own
    status makes."""
    return tasks.get(task_id)


def watch_contact_task(
    store: ContactStore,
    tasks: TaskStore,
    contact_id: str,
    now_sim: float,
    reason: str = "watch",
    source: str = "console",
) -> PendingIntent | None:
    """Mark a contact watched and register a cancellable standing task for
    it (`plans/watch-as-standing-mode/plan.md`) -- composes `set_attention`
    (the existing direct-mark tool) with a `belief.tasks.PendingIntent` of
    kind `"watch_contact"`, the same "one command, two existing registries"
    pattern `scan_area` already established for areas. Unlike `scan_area`'s
    task, a `watch_contact` task has no success/timeout lifecycle
    (`TaskStore.tick` never resolves a task whose `area` is `None`) --
    watching a contact does not "succeed" or "time out," it just continues
    until cancelled (`cancel_task`, which for this kind also returns the
    contact's attention to `"normal"`).

    Returns `None` -- no task registered, contact left untouched -- when
    `contact_id` does not exist, mirroring `set_attention`'s own "return
    whether found" contract, but as a task-or-nothing result since callers
    need the task to report or cancel it."""
    found = set_attention(store, contact_id, "watch", source=source)
    if not found:
        return None
    kind: TaskKind = "watch_contact"
    return tasks.create(
        kind=kind,
        area=None,
        created_sim=now_sim,
        deadline_sim=math.inf,
        reason=reason,
        contact_id=contact_id,
    )


def scan_point_task(
    tasks: TaskStore,
    point: GeoPosition,
    radius_m: float,
    now_sim: float,
    reason: str = "scan_point",
) -> PendingIntent:
    """Register a standing task to scan around one fixed world location
    (`point`, DCS x/z plus altitude above sea level). `radius_m` sets the
    binocular search box: `point` +- `radius_m` across the line of sight
    (azimuth) and +- `radius_m` along it (distance) -- `body._active_gaze`
    resolves it each poll. Raises `ValueError` for a non-finite or
    non-positive `radius_m` or `point` coordinate. Same shape as
    `watch_contact_task`'s task -- no area, `deadline_sim=math.inf`, no
    success/timeout lifecycle (`TaskStore.tick` skips it), ends only on
    `cancel_task`. Registers no `AttentionArea` and marks no contact.

    `point` must come from the pilot or Petrovich's own belief, never DCS
    ground truth -- this is the no-omniscience boundary, not a convention.
    Pure: does not itself turn his gaze; the gaze side reads the task."""
    if not (math.isfinite(radius_m) and radius_m > 0.0):
        raise ValueError(f"scan_point radius_m must be finite and > 0, got {radius_m}")
    if not all(math.isfinite(v) for v in (point.x, point.z, point.alt_m)):
        raise ValueError(f"scan_point point must be finite, got {point}")
    kind: TaskKind = "scan_point"
    return tasks.create(
        kind=kind,
        area=None,
        created_sim=now_sim,
        deadline_sim=math.inf,
        reason=reason,
        point=point,
        radius_m=radius_m,
    )


def attack_target_task(
    store: ContactStore,
    tasks: TaskStore,
    contact_id: str,
    now_sim: float,
    reason: str = "attack_target",
    source: str = "console",
    descriptor: str | None = None,
) -> PendingIntent | None:
    """Select `contact_id` as the standing attack-run target
    (`plans/attack-run/plan.md` Decision 2, 5) -- `watch_contact_task`'s
    direct sibling, with one difference: the attention level is
    `"priority"`, not `"watch"`, so the target's own routine callouts are
    suppressed for the run's duration (`belief.callouts`'s
    `_WATCHED_ONLY_KINDS` gate, Decision 5) rather than merely raised into
    the watched-callout family. Like `watch_contact_task`, this has no
    success/timeout lifecycle (`TaskStore.tick` never resolves a task
    whose `area` is `None`) -- it continues until `cancel_task`, which for
    this kind also returns the contact's attention to `"normal"`, the same
    "task owns the belief-state effect it registered" rule `watch_contact_
    task`/`scan_area` already follow.

    `descriptor` (Decision 6) is the `<what>` descriptor heard on the
    selecting command, stored on the task so `step` can later filter its
    candidate set by the same word without re-parsing the original
    command. `None` (the default) when none was heard, or for a `step`
    call that is only moving the existing selection (see `PendingIntent.
    descriptor`'s own docstring).

    Returns `None` -- no task registered, contact left untouched -- when
    `contact_id` does not exist, mirroring `watch_contact_task`'s own
    contract.

    **Cancels any still-active `attack_target` task before minting a new
    one** (BL-14 deep security review's required fix, `plans/attack-run/
    security-review.md` "Required fix in detail"). `TaskStore.tasks` is
    insertion-ordered and every reader of "the current attack-run target"
    (`CrewConsole._active_attack_target_task`) resolves it via `next(...
    not cancelled)`, i.e. the *oldest* still-active match -- so minting a
    second `attack_target` task without cancelling the first left guidance,
    `step`, bare `engage`, and the routine-callout suppression gate all
    silently still pointed at the stale target, while the readback for the
    new selection already spoke as if it had taken effect. Checking
    existence *before* cancelling means a bad `contact_id` (unknown
    contact) returns `None` with the existing selection left untouched,
    rather than destroying a good selection to make room for a failed one.
    Cancelling unconditionally -- even when the existing task already
    names `contact_id` -- rather than only when the contact differs, keeps
    the final attention state correct regardless of overlap: `cancel_task`
    always demotes to `"normal"` first, and the `set_attention` call below
    always promotes `contact_id` to `"priority"` last, so the order can
    never leave the freshly-selected contact demoted. This also closes the
    review's noted (non-blocking) side effect of unbounded `TaskStore`
    growth under repeated `select target`/`engage` calls.

    **The attack target is always exactly one contact** (user direction,
    2026-10-14) -- `contact_id` is a single `str`, never a collection, and
    this function's own cancel-every-active-then-promote-one sequence
    above is what keeps at most one `attack_target` task ever active at
    once, so two individual units can never be simultaneous targets. A
    tight group is not a second case the mechanism has to accommodate:
    `step` (Decision 6) walks the selection *within* a group one contact
    at a time by mutating this same task's `contact_id` in place
    (`CrewConsole._handle_step`), and the pilot approximates attacking a
    group by selecting one member of it -- group-as-target is out of
    scope by the same direction, not a precondition this code is missing."""
    if _find_contact(store, contact_id) is None:
        return None
    for existing in tasks.tasks:
        if existing.kind == "attack_target" and existing.status != "cancelled":
            cancel_task(store, tasks, existing.id)
    found = set_attention(store, contact_id, "priority", source=source)
    assert found, "contact_id existence already confirmed above"
    kind: TaskKind = "attack_target"
    return tasks.create(
        kind=kind,
        area=None,
        created_sim=now_sim,
        deadline_sim=math.inf,
        reason=reason,
        contact_id=contact_id,
        descriptor=descriptor,
    )


def cancel_task(store: ContactStore, tasks: TaskStore, task_id: str) -> bool:
    """Cancel a still-pending task and undo the belief-state effect it
    registered -- an `AttentionArea` for a `scan_area` task (the plan's
    Decision 3, user-resolved 2026-09-11: cancelling a scan stops watching
    that area entirely, not just its own success/timeout bookkeeping), or
    the watched contact's attention mark for a `watch_contact` task
    (`plans/watch-as-standing-mode/plan.md`: cancelling a watch returns the
    contact to `"normal"` attention, the same way cancelling a scan removes
    its area rather than leaving a dangling registration behind). Returns
    whether `task_id` was found -- mirrors `unwatch_area`'s/`TaskStore.
    cancel`'s own "unknown id returns `False`" convention. Reads `task.area`/
    `task.contact_id` off the found task before acting, since `TaskStore`
    itself never holds a `ContactStore` reference (see `belief.tasks.
    TaskStore.cancel`'s docstring)."""
    task = tasks.get(task_id)
    if task is None:
        return False
    tasks.cancel(task_id)
    if task.area is not None:
        store.remove_area(task.area.id)
    if task.contact_id is not None:
        set_attention(store, task.contact_id, "normal", source="cancel_task")
    return True
