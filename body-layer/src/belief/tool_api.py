"""The documented, enumerable tool surface. `TOOL_SET` is the artifact a
brain-layer or a transport can read to answer "what tools exist and what
do they do" without grepping `tools.py`'s docstrings: a `name ->
description -> callable` registry, deliberately **transport-agnostic**
(the registry is what a thin HTTP/RPC adapter wraps, not a replacement
for one).

Current mission phase has no tool of its own: it is a single global
value, a strict id-less subset of what `get_situation` already returns, so
it lives in `get_situation`'s facts payload (`facts["mission_phase"]`).

**Mission memory folds where it answers an existing question and extends
where it is a new store.** `get_contact_history` is folded rather than
given a sibling: a contact's mission-memory chain is not a subset of its
sighting/event history; it is the *same question* ("what do we know about
this contact's history") with the *same key* (`contact_id`), so a second
tool would be the duplication. `get_contact_history_with_memory` below
folds the second source under the identical key.

The two memory tools, `recall_memory`/`remember_location`, are genuinely
new: a mark, or a group belief has forgotten entirely, has no live
contact id to key on, so there is no existing tool's question for either
to be a subset of. Mission memory is the third queryable store beside
belief and the world model -- it answers questions belief cannot answer,
not a view onto one it already can."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from typing import Literal, TypeVar

import tuning
from belief import brain_queries, tools
from belief.contacts import ContactStore
from belief.enrichment import EnrichmentContext
from belief.speech import contact_line
from belief.tasks import TaskStore
from belief.waypoints import Waypoint
from mission_memory import query as mission_memory_query
from mission_memory import tools as mission_memory_tools
from mission_memory.store import MissionMemory
from perception.geometry import GeoPosition


@dataclass(frozen=True)
class ToolSpec:
    """One named tool: its brain-facing name (may differ from the
    `tools.py` function name it maps to, e.g. `poll_events` ->
    `tools.list_events`), a plain-language description, and
    the callable itself."""

    name: str
    description: str
    fn: Callable[..., object]


def _history_sort_key(entry: dict[str, object]) -> float:
    """`tools.get_contact_history`'s own private sort key, duplicated here
    rather than imported: it is one line, and importing a private name
    across a module boundary for one line is the wrong kind of DRY --
    the same judgement `implementation.md`'s point 5 already made for
    `marks._mark_position` versus `admission._build_entry_position`."""
    value = entry.get("start_sim", entry.get("t_sim", 0.0))
    assert isinstance(value, float)
    return value


def get_contact_history_with_memory(
    store: ContactStore, memory: MissionMemory, contact_id: str
) -> list[dict[str, object]]:
    """The `get_contact_history` fold: `tools.
    get_contact_history`'s belief-side sighting/event history, merged with
    this contact's mission-memory chain (`mission_memory.query.chain_for`)
    into one oldest-first ordering. Each memory entry is tagged
    `"type": "memory"` so a caller can tell the two sources apart the same
    way it already tells `"sighting"` from `"event"`; its own `struck_by`
    (from `chain_for`) carries the strike state the fold's description
    promises. An unknown `contact_id` returns `[]` for both halves, same
    as `tools.get_contact_history` alone -- this function adds a second
    source, it does not change the unknown-id behaviour of the first."""
    history = tools.get_contact_history(store, contact_id)
    chain = mission_memory_query.chain_for(memory, contact_id)
    for memory_entry in chain:
        memory_entry["type"] = "memory"
    merged = history + chain
    merged.sort(key=_history_sort_key)
    return merged


TOOL_SET: list[ToolSpec] = [
    ToolSpec(
        name="get_contacts",
        description=(
            "List current contacts, most-recently-seen first, optionally "
            "filtered to 'visible' or 'watched'."
        ),
        fn=tools.get_contacts,
    ),
    ToolSpec(
        name="describe_contact",
        description="Everything currently known about one contact, by id.",
        fn=tools.describe_contact,
    ),
    ToolSpec(
        name="get_contact_history",
        description=(
            "A contact's sighting-span and lifecycle-event history, oldest "
            "first, folded with its mission-memory chain (BL-8) -- entries "
            "marked 'memory' carry their own strike state."
        ),
        fn=get_contact_history_with_memory,
    ),
    ToolSpec(
        name="find_contact",
        description=("Search contacts by perceived classification text (e.g. 'T-72')."),
        fn=tools.find_contact,
    ),
    ToolSpec(
        name="set_attention",
        description=(
            "Mark a contact's direct attention level (ignore/normal/watch/priority)."
        ),
        fn=tools.set_attention,
    ),
    ToolSpec(
        name="watch_area",
        description=(
            "Register a watched area (a center position + radius, "
            "optionally a sector) that raises the effective attention of "
            "any contact inside it."
        ),
        fn=tools.watch_area,
    ),
    ToolSpec(
        name="get_attention_state",
        description=(
            "A contact's direct attention mark alongside its effective "
            "attention (which an AttentionArea may raise above the direct "
            "mark)."
        ),
        fn=tools.get_attention_state,
    ),
    ToolSpec(
        name="acknowledge_event",
        description="Mark one event acknowledged, by id.",
        fn=tools.acknowledge_event,
    ),
    ToolSpec(
        name="poll_events",
        description="List unacknowledged lifecycle/classification events.",
        fn=tools.poll_events,
    ),
    ToolSpec(
        name="find_place",
        description=(
            "Look up a named place in the world model by text (settlement, "
            "named place, airfield, or navaid). Matching is a plain "
            "substring match, not fuzzy -- a name like 'the LZ' or 'the "
            "ridge to the west' will not resolve. A query under 3 letters "
            "(after trimming whitespace) matches nothing."
        ),
        fn=tools.find_place,
    ),
    ToolSpec(
        name="get_situation",
        description=(
            "An aggregate sitrep: contact counts, the highest-attention "
            "contact, unacknowledged event count, and a one-line summary "
            "of our own position."
        ),
        fn=tools.get_situation,
    ),
    ToolSpec(
        name="describe_our_position",
        description=(
            "Our own current position, plus nearby world-model semantic "
            "facts (settlements, roads, water, ridges/valleys)."
        ),
        fn=tools.describe_our_position,
    ),
    ToolSpec(
        name="scan_area",
        description=(
            "Ask Petrovich to search, and report whether something "
            "relevant is subsequently found in a named area (a center "
            "position + radius, optionally a sector). This does NOT aim "
            "Petrovich at that area -- he decides where to look, this only "
            "scopes which of his own findings count as satisfying the "
            "request. A later 'failed' status means nothing was confirmed "
            "by the deadline, never that the area was confirmed empty."
        ),
        fn=tools.scan_area,
    ),
    ToolSpec(
        name="get_task_status",
        description=(
            "The current status of a scan_area task (pending/succeeded/"
            "failed/cancelled), by id. 'failed' means nothing was "
            "confirmed by the deadline -- never 'confirmed empty', since "
            "Petrovich's search was never aimed at the requested area."
        ),
        fn=tools.get_task_status,
    ),
    ToolSpec(
        name="cancel_task",
        description=(
            "Cancel a still-pending scan_area task, by id, and stop "
            "watching the area it registered."
        ),
        fn=tools.cancel_task,
    ),
    # Mission memory -- see module docstring.
    ToolSpec(
        name="recall_memory",
        description=(
            "Read the mission-memory notepad: entries newest-first, "
            "optionally filtered by kind, by a radius around a position, "
            "and by current-only (default) versus include-struck. For "
            "marks, dropped contacts, and anything else belief can no "
            "longer answer for."
        ),
        fn=mission_memory_tools.recall_memory,
    ),
    ToolSpec(
        name="remember_location",
        description=(
            "Have Petrovich mark a location in mission memory, the way a "
            "pilot 'mark here'/'mark target' voice command does -- "
            "anchor='ownship' (default) marks our own current position; "
            "anchor='target' marks the given contact_id's believed "
            "position and requires contact_id."
        ),
        fn=mission_memory_tools.remember_location,
    ),
]


# ---------------------------------------------------------------------------
# The brain-facing query-tool surface. `TOOL_SET` above is body's own tool
# registry, keyed by name/description/callable with no calling convention
# of its own. `BrainTool` is the brain's calling convention:
# `invoke(ctx, args)` where `ctx` is bound entirely by body
# (`run_brain_tool`'s closure in `body.py`) and `args` are the model's own
# (already-`belief.brain_reply`-validated) keyword values -- never a raw
# `ToolSpec.fn` call with model arguments. One hand-written adapter per
# query tool: the first seven wrap the `TOOL_SET` function of the same
# name; the Stage 2 tools (route, briefed areas, threats, between, tasks)
# read `belief.brain_queries` (plan D11). `remember_location` is
# deliberately not exposed to the brain.
# ---------------------------------------------------------------------------

#: `recall_memory`'s "near a place" filter radius. Behaviour-affecting (it
#: decides which memory entries "near Gemerek" surfaces), so it goes
#: through the tuning mechanism rather than as a bare literal --
#: unmeasured, a first guess pending flight evidence.
RECALL_MEMORY_NEAR_RADIUS_M: float = tuning.real(
    "belief.tool_api.RECALL_MEMORY_NEAR_RADIUS_M",
    5000.0,
    lo=500.0,
    hi=50000.0,
    status="agreed-guess",
)

#: The compactness rule -- a tool observation's own list is capped here,
#: with an "and N more" note for the rest, so a turn's prompt never grows
#: with the size of the contact store/memory ledger.
BRAIN_TOOL_LIST_CAP: int = 5

ParamKind = Literal[
    "str", "int", "bool", "enum", "contact_ref", "place_ref", "memory_ref", "ref"
]


@dataclass(frozen=True)
class ParamSpec:
    """One `BrainTool` parameter -- serialisable to the JSON-schema
    subset `brain-layer`'s `ToolLoopDecider` shows the model, and the
    exact shape `belief.brain_reply`'s tool-call validator checks a
    model-supplied value against: type/enum/range/length per the kind
    below, and -- for the three `*_ref` kinds -- offered-this-turn
    membership (`BrainTurn.offered`), never "any id that exists"."""

    name: str
    kind: ParamKind
    required: bool = False
    choices: tuple[str, ...] = ()
    lo: int | None = None
    hi: int | None = None
    max_len: int = 40
    #: `recall_memory`'s `near` parameter only (`place_ref | "ownship"`)
    #: -- the one place a `*_ref` kind's value may legally be something
    #: other than an offered handle. Kept as an explicit per-param flag
    #: rather than a special-cased parameter name, so the validator has
    #: one rule to read rather than a name to recognise.
    allow_ownship: bool = False


@dataclass(frozen=True)
class ToolObservation:
    """What a `BrainTool.invoke` call hands back to the brain turn -- a
    compact, model-facing projection: a one-line `summary` (never a raw
    `x`/`z`, never more than `BRAIN_TOOL_LIST_CAP` items spelled out), the
    handles this call introduced (added to `BrainTurn.offered`), and,
    for a `find_*` call that returned two or more candidates,
    `candidate_texts` -- handle -> that candidate's own short identifying
    text, which is exactly what `belief.brain_reply`'s ambiguity-evidence
    rule needs to reuse `_validate_pick`'s existing substring test
    against, the same way `belief.utterance.ReferenceCandidate.why`
    serves `_validate_pick` on the unaddressed path."""

    summary: str
    handles: tuple[str, ...] = ()
    candidate_texts: dict[str, str] = field(default_factory=dict)
    #: Plan D9: a code-ordered list (threats, between) -- the handles it
    #: showed, in order, and how many it left out. A `say` naming any of
    #: them must name all, in this order; code speaks "and N more".
    complete_list: tuple[str, ...] = ()
    more: int = 0


@dataclass
class ToolContext:
    """Bound entirely by body, never accepted from the wire -- the
    closure `body.py`'s `_brain_tool_fns` builds reads `store`/
    `enrichment` *live* off the running `ConsolePerceptionRunner`, the same
    "never capture, always read live" rule `_mark_here_fn` already follows,
    and passes `now_sim` fresh per call.

    `place_positions` is the place-handle -> resolved-position cache, populated by `_find_place_adapter` and read by
    `_recall_memory_adapter`'s `near` resolution -- it lets one tool call's
    result be used as another's input without ever putting a coordinate on
    the wire to the model (no exposed parameter is a coordinate):
    the model only ever says `near="PLACE_7"`, never a position. Mutable
    (unlike most dataclasses in this codebase) because it accumulates:
    `body.py` passes the same cache to every round and to the speech-time
    `render_ref`. A handle is still usable only once offered in the turn
    (`belief.brain_reply`)."""

    store: ContactStore
    enrichment: EnrichmentContext | None
    memory: MissionMemory
    now_sim: float
    place_positions: dict[str, GeoPosition] = field(default_factory=dict)
    #: Place handle -> its name, for speaking a `[PLACE_n]` (plan D8).
    place_names: dict[str, str] = field(default_factory=dict)
    #: The mission's waypoints and the task store, read live like `store`
    #: (plan D11). The brief page's areas come with `enrichment`.
    waypoints: tuple[Waypoint, ...] = ()
    tasks: TaskStore | None = None


@dataclass(frozen=True)
class BrainTool:
    """One tool the brain may call -- the calling convention. `name` must
    equal the `TOOL_SET` entry it wraps, where it wraps one: a second,
    narrower surface over the same underlying functions, not a parallel
    naming scheme."""

    name: str
    params: tuple[ParamSpec, ...]
    invoke: Callable[[ToolContext, Mapping[str, object]], ToolObservation]


_T = TypeVar("_T")


def _cap(items: list[_T], limit: int = BRAIN_TOOL_LIST_CAP) -> tuple[list[_T], int]:
    """The list cap, shared by every adapter below: the first `limit` items,
    plus how many were left off (0 if none)."""
    return items[:limit], max(0, len(items) - limit)


def _and_more(count: int) -> str:
    return "" if count == 0 else f", and {count} more"


def _find_contact_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    """`tools.find_contact`'s own `limit` truncates *before* enrichment, so
    this adapter enriches only the `BRAIN_TOOL_LIST_CAP` contacts it will
    actually show. The unenriched call (`enrichment` omitted) is the total
    admitted count for the "and N more" note -- cheap, since it skips
    `_add_enrichment_facts`'s world-model work entirely, and counted before
    either call truncates."""
    text = str(args["text"])
    total = len(tools.find_contact(ctx.store, text, ctx.now_sim))
    shown = tools.find_contact(
        ctx.store, text, ctx.now_sim, ctx.enrichment, limit=BRAIN_TOOL_LIST_CAP
    )
    extra = max(0, total - len(shown))
    if not shown:
        return ToolObservation(summary="no matching contacts")
    handles: list[str] = []
    candidate_texts: dict[str, str] = {}
    lines: list[str] = []
    for result in shown:
        cid = str(result["facts"]["id"])
        text_line = contact_line(result["facts"])
        handles.append(cid)
        candidate_texts[cid] = text_line
        lines.append(f"{cid}: {text_line}")
    summary = "; ".join(lines) + _and_more(extra)
    return ToolObservation(
        summary=summary,
        handles=tuple(handles),
        candidate_texts=candidate_texts if len(handles) >= 2 else {},
    )


def _list_contacts_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    """Same fix as `_find_contact_adapter` above, for `tools.get_contacts`."""
    filter_arg = args.get("filter")
    contact_filter = None if filter_arg is None else str(filter_arg)
    total = len(tools.get_contacts(ctx.store, ctx.now_sim, contact_filter))  # type: ignore[arg-type]
    shown = tools.get_contacts(
        ctx.store,
        ctx.now_sim,
        contact_filter,  # type: ignore[arg-type]
        ctx.enrichment,
        limit=BRAIN_TOOL_LIST_CAP,
    )
    extra = max(0, total - len(shown))
    if not shown:
        return ToolObservation(summary="no contacts")
    handles: list[str] = []
    lines: list[str] = []
    for result in shown:
        cid = str(result["facts"]["id"])
        handles.append(cid)
        lines.append(f"{cid}: {contact_line(result['facts'])}")
    return ToolObservation(
        summary="; ".join(lines) + _and_more(extra), handles=tuple(handles)
    )


def _describe_contact_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    contact_id = str(args["contact_ref"])
    result = tools.describe_contact(ctx.store, contact_id, ctx.now_sim, ctx.enrichment)
    if result is None:
        return ToolObservation(summary=f"{contact_id}: no such contact")
    return ToolObservation(
        summary=f"{contact_id}: {contact_line(result['facts'])}", handles=(contact_id,)
    )


def _get_contact_history_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    contact_id = str(args["contact_ref"])
    entries = get_contact_history_with_memory(ctx.store, ctx.memory, contact_id)
    if not entries:
        return ToolObservation(
            summary=f"{contact_id}: no history", handles=(contact_id,)
        )
    recent = entries[-BRAIN_TOOL_LIST_CAP:]
    extra = max(0, len(entries) - len(recent))
    lines = [_describe_history_entry(entry) for entry in recent]
    summary = f"{contact_id}: " + "; ".join(lines) + _and_more(extra)
    return ToolObservation(summary=summary, handles=(contact_id,))


def _describe_history_entry(entry: dict[str, object]) -> str:
    """One `get_contact_history_with_memory` row, compactly -- no `pos`
    (every row that carries one is a memory-chain fold entry, and position
    is a coordinate -- no raw x/z)."""
    kind = entry.get("type")
    if kind == "sighting":
        return f"seen by {entry.get('source')}"
    if kind == "event":
        return f"{entry.get('kind')}"
    if kind == "memory":
        return _describe_memory_entry(entry)
    return str(kind)


def _describe_memory_entry(entry: dict[str, object]) -> str:
    """A mission-memory entry dict (`mission_memory.query.entry_to_dict`'s
    shape), compactly and with no coordinates -- used by both the history
    fold above and `_recall_memory_adapter` below."""
    mem_kind = entry.get("kind")
    payload = entry.get("payload")
    parts = [str(mem_kind)]
    if isinstance(payload, dict) and mem_kind == "mark":
        label = payload.get("label")
        if label:
            parts.append(f"'{label}'")
    pos = entry.get("pos")
    if isinstance(pos, dict):
        landmark = pos.get("landmark")
        if landmark:
            parts.append(str(landmark))
    if entry.get("struck_by") is not None:
        parts.append("struck")
    return ", ".join(parts)


def _memory_entry_handle(entry: dict[str, object]) -> str:
    """`MARK_<index>` for a mark entry (matching the spoken "mark one"
    numbering, `MarkPayload.index`), `MEM_<seq>` for every other kind."""
    if entry.get("kind") == "mark":
        payload = entry.get("payload")
        if isinstance(payload, dict):
            index = payload.get("index")
            if isinstance(index, int):
                return f"MARK_{index}"
    return f"MEM_{entry.get('seq')}"


def _find_place_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    if ctx.enrichment is None:
        return ToolObservation(summary="world model not available")
    text = str(args["text"])
    results = tools.find_place(ctx.enrichment, text)
    shown, extra = _cap(list(results))
    if not shown:
        return ToolObservation(summary="no matching place")
    handles: list[str] = []
    candidate_texts: dict[str, str] = {}
    lines: list[str] = []
    for result in shown:
        facts = result["facts"]
        feature_id = facts.get("feature_id")
        name = str(facts.get("name"))
        handle = (
            f"PLACE_{feature_id}"
            if feature_id is not None
            else f"PLACE_{abs(hash(name)) % 100000}"
        )
        position = facts.get("position")
        if isinstance(position, dict):
            dcs = position.get("dcs")
            if isinstance(dcs, dict):
                ctx.place_positions[handle] = GeoPosition(
                    x=float(dcs["x"]), z=float(dcs["z"]), alt_m=0.0
                )
                ctx.place_names[handle] = name
        handles.append(handle)
        text_line = str(result["summary"])
        candidate_texts[handle] = text_line
        lines.append(f"{handle}: {text_line}")
    return ToolObservation(
        summary="; ".join(lines) + _and_more(extra),
        handles=tuple(handles),
        candidate_texts=candidate_texts if len(handles) >= 2 else {},
    )


def _describe_our_position_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    del args  # no parameters
    if ctx.enrichment is None:
        return ToolObservation(summary="world model not available")
    result = tools.describe_our_position(ctx.enrichment)
    return ToolObservation(summary=str(result["summary"]))


def _recall_memory_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    kind_arg = args.get("kind")
    include_struck = bool(args.get("include_struck", False))
    near = args.get("near")
    center: GeoPosition | None = None
    radius_m: float | None = None
    if near is not None:
        near_str = str(near)
        if near_str == "ownship":
            if ctx.enrichment is None:
                return ToolObservation(summary="world model not available")
            ownship = ctx.enrichment.ownship
            center = GeoPosition(x=ownship.x, z=ownship.z, alt_m=ownship.alt_m)
        else:
            center = ctx.place_positions.get(near_str)
            if center is None:
                return ToolObservation(
                    summary=f"{near_str}: not a known place this turn"
                )
        radius_m = RECALL_MEMORY_NEAR_RADIUS_M
    entries = mission_memory_tools.recall_memory(
        ctx.memory,
        kind=kind_arg,  # type: ignore[arg-type]
        center=center,
        radius_m=radius_m,
        include_struck=include_struck,
    )
    shown, extra = _cap(list(entries))
    if not shown:
        return ToolObservation(summary="nothing in memory matches")
    handles: list[str] = []
    candidate_texts: dict[str, str] = {}
    lines: list[str] = []
    for entry in shown:
        handle = _memory_entry_handle(entry)
        text_line = _describe_memory_entry(entry)
        handles.append(handle)
        candidate_texts[handle] = text_line
        lines.append(f"{handle}: {text_line}")
    return ToolObservation(
        summary="; ".join(lines) + _and_more(extra),
        handles=tuple(handles),
        candidate_texts=candidate_texts if len(handles) >= 2 else {},
    )


#: A route is listed whole up to this many waypoints -- the pilot may ask
#: about any of them.
BRAIN_ROUTE_LIST_CAP: int = 12

#: Threat and between lists show this many items, the most a spoken answer
#: carries (plan D8, Q6).
BRAIN_SPOKEN_LIST_CAP: int = 4

_NO_WORLD = ToolObservation(summary="world model not available")


def _words(ctx: ToolContext, item: brain_queries.QueryItem) -> str:
    """An item's crew words; a contact is worded the way every brain tool
    words one (`contact_line`), only when shown."""
    if item.contact_id is None:
        return item.text
    result = tools.describe_contact(
        ctx.store, item.contact_id, ctx.now_sim, ctx.enrichment
    )
    return contact_line(result["facts"]) if result is not None else "contact lost"


def _list_observation(
    ctx: ToolContext,
    heading: str,
    items: list[brain_queries.QueryItem],
    limit: int,
    empty: str,
    *,
    complete: bool = False,
) -> ToolObservation:
    if not items:
        return ToolObservation(summary=empty)
    shown, extra = _cap(items, limit)
    lines = [f"{item.handle}: {_words(ctx, item)}" for item in shown]
    handles = tuple(item.handle for item in shown)
    return ToolObservation(
        summary=f"{heading}: " + "; ".join(lines) + _and_more(extra),
        handles=handles,
        complete_list=handles if complete else (),
        more=extra if complete else 0,
    )


def _contact_items(
    ctx: ToolContext, enrichment: EnrichmentContext
) -> list[brain_queries.QueryItem]:
    return brain_queries.contact_items(
        ctx.store, enrichment.ownship, enrichment.iff_facts, ctx.now_sim
    )


def _get_route_adapter(ctx: ToolContext, args: Mapping[str, object]) -> ToolObservation:
    del args  # no parameters
    if ctx.enrichment is None:
        return _NO_WORLD
    items = brain_queries.route_items(ctx.waypoints, ctx.enrichment.ownship)
    return _list_observation(
        ctx, "route", items, BRAIN_ROUTE_LIST_CAP, "no route loaded"
    )


def _get_briefed_areas_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    del args  # no parameters
    if ctx.enrichment is None:
        return _NO_WORLD
    items = brain_queries.briefed_area_items(
        ctx.enrichment.area_picture, ctx.enrichment.ownship
    )
    return _list_observation(
        ctx,
        "briefed areas, nearest first",
        items,
        BRAIN_TOOL_LIST_CAP,
        "nothing briefed",
    )


def _get_threats_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    del args  # no parameters
    if ctx.enrichment is None:
        return _NO_WORLD
    items = brain_queries.threat_items(
        _contact_items(ctx, ctx.enrichment),
        ctx.enrichment.area_picture,
        ctx.enrichment.ownship,
    )
    return _list_observation(
        ctx,
        "threats, most dangerous first",
        items,
        BRAIN_SPOKEN_LIST_CAP,
        "no threats known",
        complete=True,
    )


def _memory_position(ctx: ToolContext, handle: str) -> tuple[float, float] | None:
    for entry in mission_memory_tools.recall_memory(ctx.memory, include_struck=True):
        if _memory_entry_handle(entry) != handle:
            continue
        pos = entry.get("pos")
        if isinstance(pos, dict):
            x, z = pos.get("x"), pos.get("z")
            if isinstance(x, (int, float)) and isinstance(z, (int, float)):
                return float(x), float(z)
    return None


def _ref_position(
    ctx: ToolContext, enrichment: EnrichmentContext, ref: str
) -> tuple[float, float] | None:
    """Where an offered handle is: waypoint, mark or memory entry, place
    found this round, briefed area or contact."""
    if ref.startswith("WP_") and ref[3:].isdigit():
        index = int(ref[3:])
        point = next((p for p in ctx.waypoints if p.index == index), None)
        return (point.x, point.z) if point is not None else None
    if ref.startswith(("MARK_", "MEM_")):
        return _memory_position(ctx, ref)
    if ref in ctx.place_positions:
        place = ctx.place_positions[ref]
        return place.x, place.z
    if ref.startswith("BRIEFED_") and ref[8:].isdigit():
        index = int(ref[8:])
        if index >= len(enrichment.area_picture.areas):
            return None
        item = brain_queries.area_item(
            index, enrichment.area_picture.areas[index], enrichment.ownship
        )
        return item.x, item.z
    contact = ctx.store.contact(ref)
    if contact is not None:
        return contact.last_position.x, contact.last_position.z
    return None


def _selected_target(ctx: ToolContext) -> str | None:
    if ctx.tasks is None:
        return None
    task = next(
        (
            t
            for t in ctx.tasks.tasks
            if t.kind == "attack_target" and t.status != "cancelled"
        ),
        None,
    )
    return task.contact_id if task is not None else None


def _get_between_adapter(
    ctx: ToolContext, args: Mapping[str, object]
) -> ToolObservation:
    """Plan D11, Q4: the target is the named ref, else the selected attack
    target, else the brain must ask the pilot which."""
    if ctx.enrichment is None:
        return _NO_WORLD
    target = args.get("target")
    ref = str(target) if target is not None else _selected_target(ctx)
    if ref is None:
        return ToolObservation(
            summary="no target named and none selected -- ask the pilot which"
        )
    end = _ref_position(ctx, ctx.enrichment, ref)
    if end is None:
        return ToolObservation(summary=f"{ref}: position not known")
    items = brain_queries.between_items(
        _contact_items(ctx, ctx.enrichment),
        ctx.enrichment.area_picture,
        ctx.enrichment.ownship,
        end[0],
        end[1],
    )
    observation = _list_observation(
        ctx,
        f"between us and {ref}, nearest first",
        items,
        BRAIN_SPOKEN_LIST_CAP,
        f"nothing known between us and {ref}",
        complete=True,
    )
    return ToolObservation(
        summary=observation.summary,
        handles=(*observation.handles, ref),
        complete_list=observation.complete_list,
        more=observation.more,
    )


def render_ref(ctx: ToolContext, ref: str) -> str | None:
    """One `[REF]` of a `say`, in crew words as of now (plan D8) -- a
    contact, waypoint, briefed area or place; `None` when it no longer
    resolves. Marks and memory entries are body's (`body.py`)."""
    enrichment = ctx.enrichment
    if enrichment is None:
        return None
    ownship = enrichment.ownship
    if ref.startswith("WP_") and ref[3:].isdigit():
        index = int(ref[3:])
        point = next((p for p in ctx.waypoints if p.index == index), None)
        return brain_queries.waypoint_words(point, ownship) if point else None
    if ref.startswith("BRIEFED_") and ref[8:].isdigit():
        index = int(ref[8:])
        areas = enrichment.area_picture.areas
        if index >= len(areas):
            return None
        return brain_queries.area_item(index, areas[index], ownship).text
    if ref.startswith("PLACE_"):
        place = ctx.place_positions.get(ref)
        name = ctx.place_names.get(ref)
        if place is None or name is None:
            return None
        return brain_queries.place_words(name, place.x, place.z, ownship)
    result = tools.describe_contact(ctx.store, ref, ctx.now_sim, enrichment)
    return contact_line(result["facts"]) if result is not None else None


_TASK_WORDS: dict[str, str] = {
    "attack_target": "attack target",
    "watch_contact": "watching",
    "scan_area": "scanning an area",
    "scan_point": "scanning a point",
}


def _get_tasks_adapter(ctx: ToolContext, args: Mapping[str, object]) -> ToolObservation:
    """What Petrovich is doing now: his open tasks, in crew words."""
    del args  # no parameters
    open_tasks = (
        [t for t in ctx.tasks.tasks if t.status == "pending"]
        if ctx.tasks is not None
        else []
    )
    if not open_tasks:
        return ToolObservation(summary="no tasks")
    shown, extra = _cap(open_tasks)
    lines: list[str] = []
    handles: list[str] = []
    for task in shown:
        words = _TASK_WORDS.get(task.kind, task.kind)
        if task.line_start is not None or task.line_from_ownship:
            words = "scanning a line"
        if task.contact_id is not None:
            result = tools.describe_contact(
                ctx.store, task.contact_id, ctx.now_sim, ctx.enrichment
            )
            if result is not None:
                # Type, no clock or range: a `say` speaks the ref's own.
                facts = {
                    k: v for k, v in result["facts"].items() if k != "relative_now"
                }
                words += f", {task.contact_id}: {contact_line(facts)}"
                handles.append(task.contact_id)
        lines.append(words)
    return ToolObservation(
        summary="tasks: " + "; ".join(lines) + _and_more(extra),
        handles=tuple(handles),
    )


BRAIN_TOOLS: tuple[BrainTool, ...] = (
    BrainTool(
        name="find_contact",
        params=(ParamSpec(name="text", kind="str", required=True, max_len=40),),
        invoke=_find_contact_adapter,
    ),
    BrainTool(
        name="get_contacts",
        params=(
            ParamSpec(
                name="filter", kind="enum", choices=("all", "visible", "watched")
            ),
        ),
        invoke=_list_contacts_adapter,
    ),
    BrainTool(
        name="describe_contact",
        params=(ParamSpec(name="contact_ref", kind="contact_ref", required=True),),
        invoke=_describe_contact_adapter,
    ),
    BrainTool(
        name="get_contact_history",
        params=(ParamSpec(name="contact_ref", kind="contact_ref", required=True),),
        invoke=_get_contact_history_adapter,
    ),
    BrainTool(
        name="find_place",
        params=(ParamSpec(name="text", kind="str", required=True, max_len=40),),
        invoke=_find_place_adapter,
    ),
    BrainTool(
        name="describe_our_position",
        params=(),
        invoke=_describe_our_position_adapter,
    ),
    BrainTool(
        name="recall_memory",
        params=(
            ParamSpec(
                name="kind",
                kind="enum",
                choices=("group", "air_defence", "attack_run", "mark", "fired_on"),
            ),
            ParamSpec(name="near", kind="place_ref", allow_ownship=True),
            ParamSpec(name="include_struck", kind="bool"),
        ),
        invoke=_recall_memory_adapter,
    ),
    BrainTool(name="get_route", params=(), invoke=_get_route_adapter),
    BrainTool(name="get_briefed_areas", params=(), invoke=_get_briefed_areas_adapter),
    BrainTool(name="get_threats", params=(), invoke=_get_threats_adapter),
    BrainTool(
        name="get_between",
        params=(ParamSpec(name="target", kind="ref"),),
        invoke=_get_between_adapter,
    ),
    BrainTool(name="get_tasks", params=(), invoke=_get_tasks_adapter),
)

#: Name -> `BrainTool`, for `belief.brain_reply`'s validator and
#: `belief.crew_console`'s dispatch -- both need O(1) lookup, not a scan.
BRAIN_TOOLS_BY_NAME: dict[str, BrainTool] = {tool.name: tool for tool in BRAIN_TOOLS}


def _param_spec_to_dict(param: ParamSpec) -> dict[str, object]:
    return {
        "name": param.name,
        "kind": param.kind,
        "required": param.required,
        "choices": list(param.choices),
        "lo": param.lo,
        "hi": param.hi,
        "max_len": param.max_len,
    }


def serialize_tool(tool: BrainTool) -> dict[str, object]:
    """One `BrainTool` -> the JSON-schema subset `brain-layer` mirrors
    into Ollama's native `tools` -- module
    independence: this process never imports `brain-layer/` code, and
    `brain-layer` never imports this one, so the wire carries the whole
    shape rather than either side assuming the other's Python types."""
    return {"name": tool.name, "params": [_param_spec_to_dict(p) for p in tool.params]}


#: Serialised once at import time -- the tool set does not change within a
#: process, so every brain turn's escalation payload reuses this same
#: tuple rather than re-serialising it per round (also keeps the prompt's
#: tool block byte-stable across rounds, R3's KV-cache-reuse point).
BRAIN_TOOL_SPECS: tuple[dict[str, object], ...] = tuple(
    serialize_tool(tool) for tool in BRAIN_TOOLS
)
