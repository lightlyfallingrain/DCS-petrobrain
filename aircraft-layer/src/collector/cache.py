"""Most-recent-state caches.

Pure in-memory bookkeeping, no I/O. `TelemetryCache` is fed by
`server.CollectorServer` (or, in tests, directly) and is what the
Mac-facing API (`GET /telemetry/latest`, `api.server`) reads from.
`WorldObjectsCache` (`plans/pb1-perception-logger/plan.md` stage 3) is its
`GET /world_objects/latest` sibling, fed from the same connection.
`PetrovichIndicationCache` (that plan's stage 4) is the same shape again,
for `GET /petrovich_indication/latest`. `PetrovichWheelCache` (BL-6, `plans/
bl6-commands-inspect-adapt/plan.md`) is the same shape once more, for
`GET /petrovich_wheel/latest`.

Originally also held a ring buffer for a `GET /telemetry/since/{timestamp}`
delta-query endpoint (plan decision 4), dropped after stage 5's live pause
test: `since()` filtered on receipt time, not content, so it returned every
paused-and-motionless sample as "new" -- not useful, and the body/brain
consumer polling model doesn't need gap-free history anyway (it can just
poll `/latest` as often as it needs). See `plans/aircraft-layer/plan.md`.

`Spu8Cache` (`plans/spu8-intercom/plan.md` Stage 1) is the same "latest of
one" shape as `PttCache`, for the SPU-8 intercom panel (pilot NET-1,
co-pilot ICS power, volume). Unlike every cache above, it also exposes
`gate_state()` -- a derived `Spu8GateState(gate_open, volume)` that
`collector.audio_sender.AudioPlaybackSender`'s real wiring consults once
per queued item, fail-safe-closed when no sample has arrived yet.

`WatchedArgsCache` (`plans/effector-sequences/plan.md` Stage 4) replaces
`CockpitSwitchCache` outright (decided, "remove") -- the generic continuous
cockpit-arg readback (`polled.toml` plus code-required args), same "latest
of one" shape, plus a **`clear()`**: a new `export_version` line means a
new `Export.lua` session whose watched set was reset, and clearing turns
the cache's stale pre-restart line into `None`, which is what tells
body-layer to re-send its `watch_args` install (`collector.server.
_handle_line`'s own `export_version` branch).

**`AiPilotWheelCache`/`FlightControlCache`/`FlightDesiredCache` also carry
this `clear()` (debug 2026-11-30, `plans/flight-lift-vector/
debug-2026-11-30-sau-restart-2.md`)** -- the same hazard `WatchedArgsCache`
was given `clear()` for applies to all three: none of the three is reset
on an `export_version` reconnect, so each kept serving its *previous*
mission's last-known mode/status sample (`fd_mode`, `fc_mode`,
`apw_parked_active`, ...) as `/latest` until the new `Export.lua` session's
own first per-frame push happened to overwrite it. Every downstream
consumer of these three feeds already treats a missing sample as "leave
state unchanged, nothing received yet" (`body.advance_flight_authority`'s
own docstring is explicit about this convention) -- `clear()` makes that
the *correct* read immediately after a reconnect, instead of a stale
cross-mission value masquerading as this mission's current state. This
was the root cause of a body-layer belief mirror (`crew_console.
flight_authority_state`) observing one stale sample from the mission that
just ended, racing against its own freshly-reset default and firing a
mode-authority edge that never really happened.

`MissionStartCache` (`plans/bl15-mission-start/plan.md`, BL-15 Stage 1) is
the same "latest of one" shape again, for the mission-start signal: a
single current fact body-layer polls for change (has `sequence` moved
since it last looked) -- two `onSimulationStart` firings between polls
mean two mission restarts happened before body-layer ever looked, and
only the latest one is still relevant.

`PayloadCache` (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage 4) is
the same "latest of one" shape again, for the ownship loadout feed --
`Export.lua` sends a line only on change, same reasoning as `PttCache`.

`AiPilotWheelCache` (`plans/flight-control/plan.md`, BL-16 mode 2, Stage
P1) is the same "latest of one" shape as `SightServoCache` -- a
**separate** cache, same reasoning that module's own docstring gives for
`SightServoCache` vs. `CockpitSwitchCache`: a dedicated per-frame rate
class, not the change-gated feeds.

`FlightControlCache` (`plans/flight-control/plan.md`, BL-16 mode 1, Stage
M1) is the same shape again, for `GET /flight_control/latest`.
"""

from __future__ import annotations

from typing import NamedTuple

from schema import (
    AiPilotWheelState,
    FlightControlState,
    FlightDesiredState,
    LineOfSightSnapshot,
    MissionStartEvent,
    PayloadSample,
    PetrovichIndicationSample,
    PetrovichWheelSample,
    PttSample,
    SightServoState,
    Spu8Sample,
    TelemetrySample,
    UnitVelocitySnapshot,
    WatchedArgsState,
    WorldObjectsSnapshot,
)


class TelemetryCache:
    """Holds the latest telemetry sample."""

    def __init__(self) -> None:
        self._latest: TelemetrySample | None = None

    def push(self, sample: TelemetrySample) -> None:
        """Record a newly-received sample as the current latest state."""
        self._latest = sample

    def latest(self) -> TelemetrySample | None:
        """Return the most recently pushed sample, or `None` if empty."""
        return self._latest


class WorldObjectsCache:
    """Holds the latest `LoGetWorldObjects` snapshot. Same shape as
    `TelemetryCache`, kept as a separate class rather than a generalized
    "latest of anything" cache -- `collector.server.CollectorServer` routes
    each incoming line to exactly one of the two by its JSON shape, and two
    small concrete classes are clearer at the call site than one generic one
    with a type parameter."""

    def __init__(self) -> None:
        self._latest: WorldObjectsSnapshot | None = None

    def push(self, snapshot: WorldObjectsSnapshot) -> None:
        """Record a newly-received snapshot as the current latest state."""
        self._latest = snapshot

    def latest(self) -> WorldObjectsSnapshot | None:
        """Return the most recently pushed snapshot, or `None` if empty."""
        return self._latest


class PetrovichIndicationCache:
    """Holds the latest `list_indication(HELPERAI_DEVICE_ID)` sample. Same
    shape as `TelemetryCache`/`WorldObjectsCache`, kept as its own small
    concrete class for the same reason `WorldObjectsCache` is -- one class
    per feed is clearer at the `collector.server` routing call site than a
    generic "latest of anything" cache."""

    def __init__(self) -> None:
        self._latest: PetrovichIndicationSample | None = None

    def push(self, sample: PetrovichIndicationSample) -> None:
        """Record a newly-received sample as the current latest state."""
        self._latest = sample

    def latest(self) -> PetrovichIndicationSample | None:
        """Return the most recently pushed sample, or `None` if empty."""
        return self._latest


class PetrovichWheelCache:
    """Holds the latest `list_indication(10)` (AI-Wheel) sample -- BL-6.
    Same shape as `PetrovichIndicationCache`, kept as its own small concrete
    class for the same reason that one is -- one class per feed is clearer
    at the `collector.server` routing call site than a generic "latest of
    anything" cache."""

    def __init__(self) -> None:
        self._latest: PetrovichWheelSample | None = None

    def push(self, sample: PetrovichWheelSample) -> None:
        """Record a newly-received sample as the current latest state."""
        self._latest = sample

    def latest(self) -> PetrovichWheelSample | None:
        """Return the most recently pushed sample, or `None` if empty."""
        return self._latest


class PttCache:
    """Holds the latest reading of the pilot's push-to-talk trigger
    (`plans/inbound-speech/plan.md` Stage 5).

    Latest-of-one, like every cache above, and the fit is closer here than
    anywhere else: the trigger is a *state*, not an event stream, and
    `Export.lua` sends a line only when it changes. A queue would hold a
    history nobody wants -- the one question a consumer ever asks is "is it
    down right now".
    """

    def __init__(self) -> None:
        self._latest: PttSample | None = None

    def push(self, sample: PttSample) -> None:
        """Record a newly-received sample as the current trigger state."""
        self._latest = sample

    def latest(self) -> PttSample | None:
        """Return the most recently pushed sample, or `None` if the trigger
        has not moved since the collector started -- the normal state at
        startup rather than an error: a trigger nobody has touched produces
        no lines at all."""
        return self._latest


class Spu8GateState(NamedTuple):
    """Snapshot `collector.audio_sender.AudioPlaybackSender` consults once
    per queued item, immediately before playback -- see that module's own
    docstring for why this is the single point gating/volume are checked.
    `Spu8Cache.gate_state()` is the only place this is constructed; kept
    here (not in `audio_sender.py`) since the cache is what actually knows
    the current SPU-8 state and `audio_sender.py` only consumes it."""

    gate_open: bool
    volume: float


class Spu8Cache:
    """Holds the latest SPU-8 intercom-panel sample (`plans/spu8-intercom/
    plan.md` Stage 1) -- pilot NET-1 (arg 377), co-pilot ICS power (arg
    664), and SPU-8 volume (arg 457). Same "latest of one" shape/reasoning
    as `PttCache`: `Export.lua` sends a line only on change, and the one
    question a consumer asks is "is the channel open right now, and how
    loud" -- not a history of switch flips.
    """

    def __init__(self) -> None:
        self._latest: Spu8Sample | None = None

    def push(self, sample: Spu8Sample) -> None:
        """Record a newly-received sample as the current panel state."""
        self._latest = sample

    def latest(self) -> Spu8Sample | None:
        """Return the most recently pushed sample, or `None` if no SPU-8
        line has arrived yet this session (the normal state at startup,
        same as `PttCache.latest`)."""
        return self._latest

    def gate_state(self) -> Spu8GateState:
        """`AudioPlaybackSender`'s real wiring (`__main__.py`) passes this
        method, unbound, as its `gate_state` provider.

        **Fail-safe-closed when no SPU-8 sample has arrived yet** (plan
        Decision 3) -- an unknown intercom state should not let anything
        through, in either direction. This is the production-path default;
        it differs deliberately from `AudioPlaybackSender`'s own
        constructor default (always-open), which exists only for call
        sites/tests that predate this feature and never wire a provider."""
        sample = self._latest
        if sample is None:
            return Spu8GateState(gate_open=False, volume=1.0)
        return Spu8GateState(gate_open=sample.gate_open, volume=sample.vol)


class UnitVelocityCache:
    """Holds the latest `UnitVelocitySnapshot` (`plans/movement-detection/
    plan.md` Stage 1). Same "latest of one" shape as `WorldObjectsCache`,
    kept as its own small concrete class for the same reason that one is --
    one class per feed is clearer at `unit_velocity_receiver`'s (and, unlike
    every cache above, the receiver's own, not `collector.server`'s) call
    site than a generic "latest of anything" cache."""

    def __init__(self) -> None:
        self._latest: UnitVelocitySnapshot | None = None

    def push(self, snapshot: UnitVelocitySnapshot) -> None:
        """Record a newly-received snapshot as the current latest state."""
        self._latest = snapshot

    def latest(self) -> UnitVelocitySnapshot | None:
        """Return the most recently pushed snapshot, or `None` if empty."""
        return self._latest


class LineOfSightCache:
    """Holds the latest `LineOfSightSnapshot` (`plans/dcs-driven-los/
    plan.md`, X-B29). Same "latest of one" shape as `UnitVelocityCache`,
    kept as its own small concrete class for the same reason that one is --
    one class per feed is clearer at `line_of_sight_receiver`'s own call
    site than a generic "latest of anything" cache."""

    def __init__(self) -> None:
        self._latest: LineOfSightSnapshot | None = None

    def push(self, snapshot: LineOfSightSnapshot) -> None:
        """Record a newly-received snapshot as the current latest state."""
        self._latest = snapshot

    def latest(self) -> LineOfSightSnapshot | None:
        """Return the most recently pushed snapshot, or `None` if empty."""
        return self._latest


class MissionStartCache:
    """Holds the latest `MissionStartEvent` (`plans/bl15-mission-start/
    plan.md`, BL-15 Stage 1) -- same "latest of one" shape as
    `TelemetryCache`/`WorldObjectsCache`: `push`/`latest`, since body-layer
    only cares whether `sequence` has moved since it last looked, not
    about draining a backlog of past events."""

    def __init__(self) -> None:
        self._latest: MissionStartEvent | None = None

    def push(self, event: MissionStartEvent) -> None:
        """Record a newly-received mission-start event as the current
        latest state."""
        self._latest = event

    def latest(self) -> MissionStartEvent | None:
        """Return the most recently pushed event, or `None` if no
        `onSimulationStart` has fired yet this collector process's
        lifetime."""
        return self._latest


class WatchedArgsCache:
    """Holds the latest `WatchedArgsState` sample (`plans/
    effector-sequences/plan.md` Stage 4) -- the generic continuous
    cockpit-arg readback that replaces `CockpitSwitchCache`. Same
    "latest of one" shape as `Spu8Cache`, plus `clear()` -- see the module
    docstring for why this is the one cache here that needs it."""

    def __init__(self) -> None:
        self._latest: WatchedArgsState | None = None

    def push(self, sample: WatchedArgsState) -> None:
        """Record a newly-received sample as the current watched state."""
        self._latest = sample

    def latest(self) -> WatchedArgsState | None:
        """Return the most recently pushed sample, or `None` if no
        watched-args line has arrived yet this session, or since the last
        `clear()` -- the normal state at startup, same as
        `Spu8Cache.latest`."""
        return self._latest

    def clear(self) -> None:
        """Drop the latest sample -- called on every `export_version`
        line (a new `Export.lua` session), so a stale pre-restart line
        reads as `None` rather than as confirmation of a watch set the new
        session never installed."""
        self._latest = None


class PayloadCache:
    """Holds the latest `PayloadSample` (`[[BL-B67]]`, `plans/
    bl-b67-atgm-run/plan.md` Stage 4) -- the ownship loadout feed
    (`LoGetPayloadInfo()` + `LoGetNameByType()`). Same "latest of one"
    shape as `PttCache`: `Export.lua` sends a line only on change, and the
    one question a consumer asks is "what's loaded right now", not a
    history of past loadouts."""

    def __init__(self) -> None:
        self._latest: PayloadSample | None = None

    def push(self, sample: PayloadSample) -> None:
        """Record a newly-received sample as the current loadout state."""
        self._latest = sample

    def latest(self) -> PayloadSample | None:
        """Return the most recently pushed sample, or `None` if no
        payload line has arrived yet this session -- the normal state at
        startup, same as `PttCache.latest`."""
        return self._latest


class AiPilotWheelCache:
    """Holds the latest `AiPilotWheelState` sample (`plans/flight-control/
    plan.md`, BL-16 mode 2, Stage P1) -- `run_ai_pilot_wheel`'s own
    per-frame status. Same "latest of one" shape as `SightServoCache`,
    plus `clear()` (debug 2026-11-30, `plans/flight-lift-vector/
    debug-2026-11-30-sau-restart-2.md`) -- see the module docstring for
    why this cache needs it, same reasoning as `WatchedArgsCache`'s own."""

    def __init__(self) -> None:
        self._latest: AiPilotWheelState | None = None

    def push(self, sample: AiPilotWheelState) -> None:
        """Record a newly-received sample as the current AI-pilot-wheel
        state."""
        self._latest = sample

    def latest(self) -> AiPilotWheelState | None:
        """Return the most recently pushed sample, or `None` if no
        AI-pilot-wheel line has arrived yet this session, or since the
        last `clear()`."""
        return self._latest

    def clear(self) -> None:
        """Drop the latest sample -- called on every `export_version`
        line (a new `Export.lua` session), so a stale pre-restart AI-
        pilot-wheel reading is never mistaken for this mission's current
        one. Same reasoning as `WatchedArgsCache.clear()`."""
        self._latest = None


class FlightControlCache:
    """Holds the latest `FlightControlState` sample (`plans/
    flight-control/plan.md`, BL-16 mode 1, Stage M1) --
    `flight_control.push_flight_control_state`'s own per-frame status.
    Same "latest of one" shape as `AiPilotWheelCache`, plus `clear()`
    (debug 2026-11-30, `plans/flight-lift-vector/
    debug-2026-11-30-sau-restart-2.md`) for the same reason."""

    def __init__(self) -> None:
        self._latest: FlightControlState | None = None

    def push(self, sample: FlightControlState) -> None:
        """Record a newly-received sample as the current flight-control
        state."""
        self._latest = sample

    def latest(self) -> FlightControlState | None:
        """Return the most recently pushed sample, or `None` if no
        flight-control line has arrived yet this session, or since the
        last `clear()`."""
        return self._latest

    def clear(self) -> None:
        """Drop the latest sample -- called on every `export_version`
        line (a new `Export.lua` session), so a stale pre-restart
        flight-control reading is never mistaken for this mission's
        current one. Same reasoning as `WatchedArgsCache.clear()`."""
        self._latest = None


class FlightDesiredCache:
    """Holds the latest `FlightDesiredState` sample (`plans/
    flight-desired-state/plan.md`, BL-16 Stages 1-2) --
    `flight_desired.push_flight_desired_state`'s own per-frame status.
    Same "latest of one" shape as `FlightControlCache`, plus `clear()`
    (debug 2026-11-30, `plans/flight-lift-vector/
    debug-2026-11-30-sau-restart-2.md`) -- this is the one of the three
    whose staleness was actually observed live: a stale pre-restart
    `fd_mode` ("m1", the previous mission's last mode) served as this
    mission's `/latest` raced body-layer's own freshly-reset mirror and
    fired `controls_to_petrovich_edge`/`controls_to_player_edge` for a
    mode change that never happened this mission -- see the debug
    report's root-cause section."""

    def __init__(self) -> None:
        self._latest: FlightDesiredState | None = None

    def push(self, sample: FlightDesiredState) -> None:
        """Record a newly-received sample as the current flight-desired
        state."""
        self._latest = sample

    def latest(self) -> FlightDesiredState | None:
        """Return the most recently pushed sample, or `None` if no
        flight-desired line has arrived yet this session, or since the
        last `clear()`."""
        return self._latest

    def clear(self) -> None:
        """Drop the latest sample -- called on every `export_version`
        line (a new `Export.lua` session), so a stale pre-restart
        `fd_mode`/mode-authority reading is never mistaken for this
        mission's current one. Same reasoning as `WatchedArgsCache.
        clear()`."""
        self._latest = None


class SightServoCache:
    """Holds the latest `SightServoState` sample (`plans/
    9k113-sight-pointing/plan.md`, BL-B80 v2) -- the DCS-slave servo's own
    per-frame status. Same "latest of one" shape as `CockpitSwitchCache`,
    a **separate** cache rather than a shared one because the two feeds
    change at different rates (see `schema.sight_servo`'s own module
    docstring, "Departure, stated")."""

    def __init__(self) -> None:
        self._latest: SightServoState | None = None

    def push(self, sample: SightServoState) -> None:
        """Record a newly-received sample as the current servo state."""
        self._latest = sample

    def latest(self) -> SightServoState | None:
        """Return the most recently pushed sample, or `None` if no
        sight-servo line has arrived yet this session."""
        return self._latest
