"""`BriefingState`/`advance_briefing_state` -- the single construction site (besides the
runner-field default, `body.ConsolePerceptionRunner.briefing_state`) for
`BriefingState`, and the one place the "when" of this behaviour lives
(root `CLAUDE.md`, "Behaviour as actions and params"): what mission key is
current, whether its route/reading has arrived, when a full run should be
requested, when an in-flight run should be told to finish or cancel, and
when each of the three proactive lines becomes due. `body.py`'s poll loop
calls this once per poll with whatever it observed that poll (a reset,
a result the `belief.mission_reading_client.MissionInterpreterClient`
background thread deposited, a lift-off edge) and otherwise makes no
decision of its own -- it only forwards whatever commands this function
asks for to that client, and sets whichever `CrewConsole` pending-line
flag this function's `BriefingEvents` asks for.

**Why the caller passes in the *pre-reset* state, not `runner.
briefing_state` read fresh.** `body._reset_mission_state` resets every
non-preserved `ConsolePerceptionRunner` field (including `briefing_state`)
back to its declared default via `reset_for_new_mission`'s `__init__`
re-run, before this module is ever consulted -- by the time `body.py`
could read `runner.briefing_state` after that call, whatever key/phase was
active the moment before the reset is already gone. So the caller captures
it first (mirroring `_check_for_new_mission`'s own `pre_reset_t_sim`
capture) and this module decides the whole transition -- including
whether an old run needs cancelling -- from that captured value, never
from the field the reset already wiped.

**Two result kinds flow in, from two different MI responses, because
they carry different guarantees.** A `RouteResultInput` (the model-free
route read, `PUT /missions/{key}` or its `route`/`start_kind` pair inside
`GET /readings/{key}`) carries plain, untagged `x`/`y` and no theatre at
all -- it is enough to classify cold/hot/air and to supply a route, but
not enough to trust across a theatre mismatch,
since it carries no theatre to check. A `StatusResultInput` carrying a
`"done"` state's `reading` is the full compact `RuntimeMissionUnderstanding`
(`belief.mission_phase.load_mission_understanding_data`), Tagged
throughout, including a real `theatre` -- checked against the
DCS-reported theatre this module already holds (`state.theatre`, set at
the mission-start event, DCS authoritative) before it is ever trusted.
A route result's
`place_name` is always `None` (MI's own model-free read never calls the
world model) -- carried straight into `mission_phase.CompactRoutePoint`
with a synthesized `epistemic_status="FACT"` (it is a deterministic parse
of the mission file, no judgement involved) and
`basis=("mission-interpreter:route_read",)`, so `BriefingState.
mission_reading.route` is the *same* type (`mission_phase.
CompactRoutePoint`) whichever result produced it -- its consumers read
one shape, not two.

**The construction-site discipline** (the `ParkedFlightState`
precedent): this dataclass is never directly
constructed with arguments anywhere in this file -- `advance_briefing_
state` and its helpers build every new state with `dataclasses.
replace(...)`, starting from `previous`. The one bare reference to this
class anywhere in this codebase is `body.py`'s own runner-field default
(`field(default_factory=BriefingState)`, no parens -- a reference to the
class, not a call), the zero-argument case this module never needs to
reconstruct by hand. Grep-enforced by `test_briefing.py`."""

from __future__ import annotations

import logging
import re
from collections.abc import Mapping
from dataclasses import dataclass, field, replace
from typing import Any, Literal

import tuning
from belief.area_picture import AreaPicture
from belief.mission_phase import (
    CompactRoutePoint,
    MissionPhaseInfo,
    load_mission_understanding_data,
)

logger = logging.getLogger(__name__)

#: How long body-layer waits, from the moment a mission key enters
#: `"lookup"` or `"running"`, for the MI service to answer at all, before
#: giving up and speaking "Unable briefing." (cold starts only). A
#: behaviour-affecting constant (it decides when he says "unable"), so it
#: goes through `tuning.py` rather than a bare literal. 30 s: longer than
#: an MI service restart, shorter than a cold start's taxi (not measured).
MI_UNREACHABLE_GIVE_UP_S: float = tuning.real(
    "belief.briefing.MI_UNREACHABLE_GIVE_UP_S",
    30.0,
    lo=5.0,
    hi=300.0,
    status="judgement",
)

BriefingPhase = Literal["idle", "lookup", "route_only", "running", "ready", "failed"]
RadioPresetsHz = tuple[tuple[str, int, int], ...]

#: Phases in which the mission interpreter may still need its own model
#: (`lookup` can still become a full `running` run). The brain's Qwen
#: warm-up waits for any other phase (`plans/brain-tool-calls/plan.md` D7).
MI_BUSY_PHASES: frozenset[BriefingPhase] = frozenset({"lookup", "running"})

#: `GET /readings/{key}`'s own closed `state` vocabulary (mission-
#: interpreter's `service/runs.py`) that this module treats as "the run
#: has reached a terminal (non-"done") outcome" -- `"failed"` and
#: `"cancelled"`. `"done"` is handled separately (it carries the reading).
_MI_TERMINAL_FAILURE_STATES = frozenset({"failed", "cancelled"})


@dataclass(frozen=True, slots=True)
class MissionReading:
    """`runner.mission_reading` -- key, theatre and source path for
    provenance, the parsed route (and, once a full run lands, phases too),
    briefing callsign prefixes for speech and the full compact artifact
    as last received."""

    key: str
    theatre: str
    source_path: str | None
    route: tuple[CompactRoutePoint, ...]
    phases: tuple[MissionPhaseInfo, ...] = ()
    compact_artifact: dict[str, Any] | None = None
    #: The front and areas the pilot sent from the brief page's
    #: questions box (`belief.area_picture`), empty until one arrives.
    area_picture: AreaPicture = field(default_factory=AreaPicture)
    callsign_flights: tuple[str, ...] = ()


def _briefing_callsign_flights(artifact: Mapping[str, Any]) -> tuple[str, ...]:
    """Collect named flight prefixes from the current compact briefing."""
    tagged = artifact.get("briefing_facts")
    facts = tagged.get("value") if isinstance(tagged, Mapping) else None
    if not isinstance(facts, Mapping):
        return ()
    labels = [facts.get("own_callsign")]
    flights = facts.get("friendly_flights")
    if isinstance(flights, list):
        labels.extend(
            flight.get("callsign") for flight in flights if isinstance(flight, Mapping)
        )
    prefixes: set[str] = set()
    for label in labels:
        if not isinstance(label, str):
            continue
        for component in label.split(","):
            match = re.fullmatch(r"([A-Za-z]+) *([0-9])(?: *[0-9])?", component.strip())
            if match is not None:
                prefixes.add(match[1].lower() + match[2])
    return tuple(sorted(prefixes))


@dataclass(frozen=True, slots=True)
class BriefingState:
    """`runner.briefing_state`. Constructing this with no arguments (the
    runner field's own default, and every mission-start reset's resulting
    value) is the only direct construction site -- every other value flows
    through `advance_briefing_state` via `dataclasses.replace`, enforced
    by `test_briefing.py`'s construction-site grep test."""

    phase: BriefingPhase = "idle"
    key: str | None = None
    theatre: str | None = None
    #: `None` until a route result has classified this mission's start
    #: kind; thereafter whether it is a **ground start** -- cold or hot
    #: (user's rule: a hot ground start runs MI properly; an air start
    #: stays route-only) -- for the rest of this mission.
    ground_start: bool | None = None
    #: The last `GET /readings/{key}` `state` string seen for this key, or
    #: `None` before any status result has arrived -- for the record only
    #: (MI has no questions console).
    mi_status: str | None = None
    #: Set once the lift-off edge has told MI this key is airborne (the
    #: questions box locks) -- guards against sending it twice.
    airborne_sent: bool = False
    #: The newest `edits/areas` revision applied to `mission_reading`; a
    #: result at or below it is stale and dropped.
    areas_revision: int = 0
    #: When the areas were last asked for (`time.monotonic()`), `None`
    #: before the first ask.
    areas_polled_wall: float | None = None
    #: `time.monotonic()` this key entered `"lookup"`/`"running"` -- the
    #: anchor `MI_UNREACHABLE_GIVE_UP_S` is measured from. Reset to the
    #: current call's `now_wall` on every phase entry into either state,
    #: and again on every MI status answer for this key while `"running"`
    #: (so the bound measures MI silence, not run length),
    #: `None` otherwise (nothing to time out from `"route_only"`/`"ready"`/
    #: `"failed"`/`"idle"`).
    resolving_since_wall: float | None = None
    #: `True` when this key was entered via the *adopted first event*
    #: (`body.py` started mid-mission, with nothing to reset) rather than a
    #: genuine DCS mission (re)start -- set once, at `_advance_on_reset`,
    #: from the caller's own `adopted` argument, and read exactly once, by
    #: `_apply_route_result`'s cold branch, to suppress `request_full_key`
    #: (an adopted mid-mission event never starts a model run). Always
    #: `False` for a genuine
    #: reset, regardless of `previous.adopted` -- each reset builds a fresh
    #: value for this field rather than inheriting it via `replace`.
    adopted: bool = False
    #: Mission-authored presets from the validated model-free route result.
    radio_presets_hz: RadioPresetsHz = ()
    run_token: str | None = None

    bingo_fuel_kg: int | None = None

    def radio_preset_hz(self, radio: str, channel: int) -> int | None:
        """Resolve a cockpit radio and channel for the current mission."""
        if type(channel) is not int:
            return None
        for name, number, hz in self.radio_presets_hz:
            if name == radio and number == channel:
                return hz
        return None


@dataclass(frozen=True, slots=True)
class BriefingEvents:
    """One-shot outputs of a single `advance_briefing_state` call --
    never re-derived from the returned `BriefingState` later, since each
    only fires on the edge that produced it, not once per poll a
    condition happens to still hold.

    The `*_key` fields are commands for `body.py` to forward to
    `belief.mission_reading_client.MissionInterpreterClient` verbatim
    (an action with explicit params, root CLAUDE.md's "Behaviour as
    actions and params") -- this module decides *when*, the client
    decides *how*."""

    say_ready: bool = False
    say_unable: bool = False
    start_route_key: str | None = None
    request_full_key: str | None = None
    cancel_key: str | None = None
    #: Ask MI for the areas newer than `areas_since` ...
    fetch_areas_key: str | None = None
    #: ... or, at lift-off, tell MI this key is airborne and fetch them
    #: one last time.
    airborne_key: str | None = None
    areas_since: int = 0


#: How often, on the ground with the reading in, body-layer asks MI whether
#: the pilot has sent new areas. How soon a Send reaches Petrovich
#: while taxiing; nothing in flight depends on it, so a plain literal.
AREAS_POLL_INTERVAL_S = 3.0


@dataclass(frozen=True, slots=True)
class AreasResultInput:
    """A drained areas result: `picture` already parsed and checked
    (`belief.area_picture.parse_area_picture`) by the client."""

    key: str
    revision: int
    picture: AreaPicture


@dataclass(frozen=True, slots=True)
class RouteResultInput:
    """What `advance_briefing_state` needs from a drained `RouteResult` --
    a narrow view, not the client's own dataclass, so this module stays
    import-free of `belief.mission_reading_client` (the client imports
    this module, not the other way around)."""

    key: str
    route: tuple[tuple[int, float, float], ...] | None
    start_kind: Literal["cold", "hot", "air"] | None
    error: str | None
    radio_presets_hz: RadioPresetsHz = ()
    run_token: str | None = None


@dataclass(frozen=True, slots=True)
class StatusResultInput:
    """Same narrowing for a drained `StatusResult`."""

    key: str
    state: str
    reading: dict[str, Any] | None
    reason: str | None


def _route_point_from_plain(index: int, x: float, y: float) -> CompactRoutePoint:
    """A `RouteResult`'s own plain, untagged route point -> `mission_
    phase.CompactRoutePoint`, synthesizing the `Tagged` envelope fields --
    see module docstring's "Two result kinds" section for why `FACT` is
    correct here (not a guess at a missing field)."""
    return CompactRoutePoint(
        index=index,
        x=x,
        y=y,
        place_name=None,
        epistemic_status="FACT",
        basis=("mission-interpreter:route_read",),
    )


def mission_reading_from_route_result(
    key: str, theatre: str, route: tuple[tuple[int, float, float], ...]
) -> MissionReading:
    """Builds a route-only `MissionReading` (no phases, no full artifact
    yet) from a `RouteResultInput`'s own `(index, x, y)` tuples -- every
    coordinate already `math.isfinite`-checked by the caller (`belief.
    mission_reading_client.MissionInterpreterClient`'s own wire parse), so
    this function does not re-check; it only re-wraps into the shared
    `CompactRoutePoint` shape (module docstring)."""
    return MissionReading(
        key=key,
        theatre=theatre,
        source_path=None,
        route=tuple(_route_point_from_plain(i, x, y) for i, x, y in route),
    )


def mission_reading_from_full_reading(
    key: str, source_path: str | None, reading: dict[str, Any]
) -> MissionReading | None:
    """Builds a full `MissionReading` from a `"done"` `StatusResultInput`'s
    own `reading` dict (MI's compact `RuntimeMissionUnderstanding`, as
    received over HTTP) via `belief.mission_phase.
    load_mission_understanding_data` -- the same Tagged-envelope parser
    `load_mission_understanding` uses for the file-based artifact,
    including that parser's own `math.isfinite` route-coordinate check.

    Returns `None` on any parse failure (malformed/missing field) --
    logged, never raised: this is a live HTTP response from a process
    on the LAN, not a one-time startup file read, so the "fail loud" the
    file loader uses would take down the poll loop over a malformed
    reply instead of just discarding it, the same posture `_reply_from_
    dict` in `belief.brain_client` already takes for a malformed
    `GET /replies/poll` item."""
    try:
        data = load_mission_understanding_data(reading)
    except (ValueError, TypeError) as exc:
        logger.warning("malformed full reading for key %s (%s) -- discarding", key, exc)
        return None
    return MissionReading(
        key=key,
        theatre=data.theatre.value if data.theatre is not None else "",
        source_path=source_path,
        route=data.route,
        phases=data.phases,
        compact_artifact=reading,
        callsign_flights=_briefing_callsign_flights(reading),
    )


def advance_briefing_state(
    previous: BriefingState,
    mission_reading: MissionReading | None,
    *,
    reset: bool,
    adopted: bool = False,
    event_key: str | None,
    event_theatre: str | None,
    on_ground: bool,
    route_result: RouteResultInput | None,
    status_result: StatusResultInput | None,
    lifted_off: bool,
    now_wall: float,
    areas_result: AreasResultInput | None = None,
) -> tuple[BriefingState, MissionReading | None, BriefingEvents]:
    """Advance `previous` by exactly one poll's worth of observations.
    Called every poll from `body.py`'s poll loop, unconditionally --
    every parameter besides `previous`/`mission_reading`/`now_wall`
    degrades to "nothing happened this poll" at its own declared default
    (`reset=False`, both results `None`, `lifted_off=False`), so a quiet
    poll is a near no-op (only the give-up timer is re-checked).

    `adopted` (default `False`, meaningful only when `reset=True`) is
    `body.py`'s own distinction between a genuine DCS mission (re)start
    and the adopted-first-event case (this process started mid-mission,
    nothing to reset) -- see `_advance_on_reset`'s docstring for why this
    module, not `body.py`, has to carry it past the reset transition.

    Returns `(new_state, new_mission_reading, events)` -- `mission_
    reading` is threaded through explicitly (not a field on `BriefingState`
    itself) because it is a richer, larger object `body.py` already holds
    separately (`runner.mission_reading`), reset the same poll `state`
    goes back to `"idle"`/`"lookup"`/`"failed"` on a mission start."""
    if reset:
        return _advance_on_reset(
            previous, event_key, event_theatre, on_ground, now_wall, adopted
        )

    state = previous
    events = BriefingEvents()

    if route_result is not None:
        state, mission_reading, events, handled = _apply_route_result(
            state, mission_reading, route_result, now_wall, on_ground
        )
        if handled:
            return state, mission_reading, events

    if status_result is not None and status_result.key == state.key:
        state, mission_reading, events = _apply_status_result(
            state, mission_reading, status_result, events, now_wall
        )

    state, mission_reading, events = _apply_areas(
        state, mission_reading, events, areas_result, lifted_off, on_ground, now_wall
    )

    state, events = _apply_give_up_timer(state, events, now_wall, on_ground)

    return state, mission_reading, events


def _apply_areas(
    state: BriefingState,
    mission_reading: MissionReading | None,
    events: BriefingEvents,
    areas_result: AreasResultInput | None,
    lifted_off: bool,
    on_ground: bool,
    now_wall: float,
) -> tuple[BriefingState, MissionReading | None, BriefingEvents]:
    """The pilot's areas. Applied when newer than what is
    held; asked for every `AREAS_POLL_INTERVAL_S` while on the ground with
    a ground-start reading in; at the lift-off edge, MI is told the key is
    airborne (Send locks) and the areas are fetched one last time."""
    if (
        areas_result is not None
        and areas_result.key == state.key
        and mission_reading is not None
        and areas_result.revision > state.areas_revision
    ):
        state = replace(state, areas_revision=areas_result.revision)
        mission_reading = replace(mission_reading, area_picture=areas_result.picture)
    if state.key is None or not state.ground_start or state.airborne_sent:
        return state, mission_reading, events
    if lifted_off and state.phase in ("running", "ready"):
        state = replace(state, airborne_sent=True)
        events = replace(
            events, airborne_key=state.key, areas_since=state.areas_revision
        )
    elif (
        on_ground
        and state.phase == "ready"
        and (
            state.areas_polled_wall is None
            or now_wall - state.areas_polled_wall >= AREAS_POLL_INTERVAL_S
        )
    ):
        state = replace(state, areas_polled_wall=now_wall)
        events = replace(
            events, fetch_areas_key=state.key, areas_since=state.areas_revision
        )
    return state, mission_reading, events


def _advance_on_reset(
    previous: BriefingState,
    event_key: str | None,
    event_theatre: str | None,
    on_ground: bool,
    now_wall: float,
    adopted: bool,
) -> tuple[BriefingState, None, BriefingEvents]:
    """Every mission (re)start,
    including the adopted first event (`body.py`'s own `first_event_
    adopted` case passes `reset=True` here too -- both are "clean slate,
    adopt this key" from this module's perspective). **Not** a difference
    this function can ignore, though: an adopted mid-mission event never
    starts a full MI run, and that decision is made later, by `_apply_
    route_result`'s cold branch, once this key's start kind is known --
    too late for `body.py`'s own call site to supply the distinction
    itself. So `adopted` is carried on the new `BriefingState` (`new_
    state.adopted` below) rather than consulted here directly; this
    function's own behaviour (load the route either way, via `start_
    route_key`) is identical for both cases.

    A different key cancels an in-flight `"running"` run; the same key
    while `"running"` needs no special case at all -- re-issuing
    `start_route_key`/(later) a full-run request against the identical
    key is idempotent on the MI side."""
    cancel_key = (
        previous.key
        if previous.phase == "running" and previous.key != event_key
        else None
    )
    if event_key is None:
        return (
            replace(
                previous,
                phase="failed",
                key=None,
                theatre=event_theatre,
                ground_start=None,
                mi_status=None,
                airborne_sent=False,
                areas_revision=0,
                areas_polled_wall=None,
                resolving_since_wall=None,
                adopted=False,
                radio_presets_hz=(),
                run_token=None,
                bingo_fuel_kg=None,
            ),
            None,
            BriefingEvents(say_unable=on_ground, cancel_key=cancel_key),
        )
    return (
        replace(
            previous,
            phase="lookup",
            key=event_key,
            theatre=event_theatre,
            ground_start=None,
            mi_status=None,
            airborne_sent=False,
            areas_revision=0,
            areas_polled_wall=None,
            resolving_since_wall=now_wall,
            adopted=adopted,
            radio_presets_hz=(),
            run_token=None,
            bingo_fuel_kg=None,
        ),
        None,
        BriefingEvents(start_route_key=event_key, cancel_key=cancel_key),
    )


def _apply_route_result(
    state: BriefingState,
    mission_reading: MissionReading | None,
    route_result: RouteResultInput,
    now_wall: float,
    on_ground: bool,
) -> tuple[BriefingState, MissionReading | None, BriefingEvents, bool]:
    """`handled` is `True` when this result
    produced a real transition (so the caller returns immediately, same
    poll); `False` for a dropped (not-current-key) result, so the caller
    keeps evaluating status/lift-off/give-up for the *current* key this
    same poll."""
    if route_result.key != state.key:
        logger.info(
            "dropping route result for key %s (current key is %s)",
            route_result.key,
            state.key,
        )
        return state, mission_reading, BriefingEvents(), False
    if route_result.error is not None:
        logger.warning(
            "route read failed for key %s: %s", state.key, route_result.error
        )
        # `say_unable=on_ground`, not `bool(state.ground_start)` (unlike `_apply_
        # status_result`'s two failure branches): the start kind is never
        # known at this point (the route fetch itself is what would have
        # supplied it), so there is no cold/hot/air to condition on. User's
        # choice: on the ground he cannot tell hot from cold either, so he
        # says "unable" regardless of what the start would have turned out
        # to be; in the air the failure is logged only, same reasoning
        # `_apply_give_up_timer`'s own `"lookup"` branch carries.
        return (
            replace(state, phase="failed", resolving_since_wall=None),
            mission_reading,
            BriefingEvents(say_unable=on_ground),
            True,
        )
    if route_result.route is None or route_result.start_kind is None:
        return state, mission_reading, BriefingEvents(), False
    ground_start = route_result.start_kind in ("cold", "hot")
    # An adopted mid-mission event never starts a full run, however it
    # classifies --
    # `run_full` is `False` for an adopted cold start, so it takes the
    # same route-only, no-timer path as a hot/air start (`state.adopted`
    # is not otherwise consulted below; `cold` is still recorded on the
    # new state for provenance, even though nothing further ever reads it
    # for this key -- no run is requested, so no status result or give-up
    # timer edge will ever fire for it).
    run_full = ground_start and not state.adopted
    new_reading = mission_reading_from_route_result(
        state.key, state.theatre or "", route_result.route
    )
    new_state = replace(
        state,
        phase="running" if run_full else "route_only",
        ground_start=ground_start,
        resolving_since_wall=now_wall if run_full else None,
        radio_presets_hz=route_result.radio_presets_hz,
        run_token=route_result.run_token,
    )
    events = (
        BriefingEvents(request_full_key=state.key) if run_full else BriefingEvents()
    )
    return new_state, new_reading, events, True


def _apply_status_result(
    state: BriefingState,
    mission_reading: MissionReading | None,
    status_result: StatusResultInput,
    events: BriefingEvents,
    now_wall: float,
) -> tuple[BriefingState, MissionReading | None, BriefingEvents]:
    """Apply one MI status result for the current key.

    Any answer from the MI service while `"running"` -- queued, running,
    awaiting answers -- restarts the give-up clock: `MI_UNREACHABLE_GIVE_
    UP_S` bounds how long the service may stay *silent*, not how long a
    model run may take (a real reading runs for minutes; a clock running
    from the full-run request would give up on every real run)."""
    state = replace(state, mi_status=status_result.state)
    if state.phase == "running":
        state = replace(state, resolving_since_wall=now_wall)

    if status_result.state == "done" and status_result.reading is not None:
        full_reading = mission_reading_from_full_reading(
            status_result.key,
            mission_reading.source_path if mission_reading is not None else None,
            status_result.reading,
        )
        if full_reading is None:
            return state, mission_reading, events
        if mission_reading is not None:
            # Areas already applied (sent while the run was still going)
            # survive the full reading replacing the route-only one.
            full_reading = replace(
                full_reading, area_picture=mission_reading.area_picture
            )
        if state.theatre is not None and full_reading.theatre != state.theatre:
            logger.error(
                "full reading for key %s reports theatre %r, DCS reports %r -- "
                "discarding, refusing to call this mission briefed",
                state.key,
                full_reading.theatre,
                state.theatre,
            )
            new_state = replace(state, phase="failed", resolving_since_wall=None)
            return (
                new_state,
                mission_reading,
                replace(events, say_unable=bool(state.ground_start)),
            )
        was_ready = state.phase == "ready"
        new_state = replace(state, phase="ready", resolving_since_wall=None)
        if not was_ready:
            events = replace(events, say_ready=bool(state.ground_start))
        return new_state, full_reading, events

    if status_result.state in _MI_TERMINAL_FAILURE_STATES:
        was_failed = state.phase == "failed"
        new_state = replace(state, phase="failed", resolving_since_wall=None)
        if not was_failed:
            events = replace(events, say_unable=bool(state.ground_start))
        return new_state, mission_reading, events

    return state, mission_reading, events


def _apply_give_up_timer(
    state: BriefingState, events: BriefingEvents, now_wall: float, on_ground: bool
) -> tuple[BriefingState, BriefingEvents]:
    """The "unreachable past give-up" case -- the `"failed"/"cancelled"`
    case is `_apply_status_result`'s. Fires only
    from `"lookup"`/`"running"` (the only two phases that set `resolving_
    since_wall`). In `"lookup"` the start kind is not known yet, so
    `say_unable` follows the user's choice: on the ground only, since he
    cannot tell hot from cold either; silent in the air. `"running"` is only ever
    reached when `cold is True`, so "iff cold" is unconditionally true
    there -- `on_ground` plays no part once the start kind is known."""
    if (
        state.phase not in ("lookup", "running")
        or state.resolving_since_wall is None
        or now_wall - state.resolving_since_wall < MI_UNREACHABLE_GIVE_UP_S
    ):
        return state, events
    logger.error(
        "mission interpreter did not answer for key %s within %.0fs -- giving up, "
        "refusing to call this mission briefed",
        state.key,
        MI_UNREACHABLE_GIVE_UP_S,
    )
    say_unable = on_ground if state.phase == "lookup" else True
    return replace(state, phase="failed", resolving_since_wall=None), replace(
        events, say_unable=say_unable
    )


__all__ = [
    "MI_UNREACHABLE_GIVE_UP_S",
    "BriefingEvents",
    "BriefingPhase",
    "BriefingState",
    "MissionReading",
    "RouteResultInput",
    "StatusResultInput",
    "advance_briefing_state",
    "mission_reading_from_full_reading",
    "mission_reading_from_route_result",
]
