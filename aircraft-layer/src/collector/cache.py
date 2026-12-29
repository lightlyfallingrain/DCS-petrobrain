"""Most-recent-state caches.

Pure in-memory bookkeeping, no I/O. `TelemetryCache` is fed by
`server.CollectorServer` (or, in tests, directly) and is what the
Mac-facing API (`GET /telemetry/latest`, `api.server`) reads from. Every
other cache here is the same "latest of one" shape for its own feed --
one small concrete class per feed is clearer at the routing call site than
a generic "latest of anything" cache. No history is kept: consumers poll
`/latest` as often as they need, and a receipt-time delta query would
report paused, motionless samples as "new".

`Spu8Cache` also exposes `gate_state()` -- a derived
`Spu8GateState(gate_open, volume)` that
`collector.audio_sender.AudioPlaybackSender`'s real wiring consults once
per queued item, fail-safe-closed when no sample has arrived yet.

`WatchedArgsCache`, `AiPilotWheelCache`, `FlightControlCache` and
`FlightDesiredCache` also carry **`clear()`**: a new `export_version` line
means a new `Export.lua` session, and clearing turns each cache's stale
pre-restart line into `None` (`collector.server._handle_line`'s own
`export_version` branch). For `WatchedArgsCache`, `None` is what tells
body-layer to re-send its `watch_args` install. For the three mode/status
caches, every downstream consumer treats a missing sample as "leave state
unchanged, nothing received yet" (`body.advance_flight_authority`'s own
docstring) -- `clear()` makes that the correct read right after a
reconnect, instead of the previous mission's last mode/status sample
masquerading as this mission's current state (which would fire a
mode-authority edge in body-layer's belief mirror that never happened).

`MissionStartCache` holds a single current fact body-layer polls for
change (has `sequence` moved since it last looked) -- two
`onSimulationStart` firings between polls mean two mission restarts
happened before body-layer ever looked, and only the latest one is still
relevant.

`SightServoCache`, `AiPilotWheelCache`, `FlightControlCache` and
`FlightDesiredCache` hold per-frame feeds, a different rate class from the
change-gated ones (PTT, SPU-8, payload, watched args).
"""

from __future__ import annotations

import time
from dataclasses import replace
from typing import NamedTuple

from schema import (
    AiPilotWheelState,
    FlightControlState,
    FlightDesiredState,
    FlightRosterState,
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
from schema.gather import GatherAnswer
from schema.roads_airbases import AirbasesAnswer, RoadsAnswer
from schema.scenery import SceneryAnswer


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
    """Holds the latest `list_indication(10)` (AI-Wheel) sample."""

    def __init__(self) -> None:
        self._latest: PetrovichWheelSample | None = None

    def push(self, sample: PetrovichWheelSample) -> None:
        """Record a newly-received sample as the current latest state."""
        self._latest = sample

    def latest(self) -> PetrovichWheelSample | None:
        """Return the most recently pushed sample, or `None` if empty."""
        return self._latest


class PttCache:
    """Holds the latest reading of the pilot's push-to-talk trigger.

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
    """Holds the latest SPU-8 intercom-panel sample -- pilot NET-1 (arg
    377), co-pilot ICS power (arg 664), and SPU-8 volume (arg 457). Same
    "latest of one" shape/reasoning as `PttCache`: `Export.lua` sends a line
    only on change, and the one question a consumer asks is "is the channel
    open right now, and how loud" -- not a history of switch flips.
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

        **Fail-safe-closed when no SPU-8 sample has arrived yet** -- an
        unknown intercom state should not let anything through, in either
        direction. This is the production-path default; it differs
        deliberately from `AudioPlaybackSender`'s own constructor default
        (always-open), which is for call sites/tests that never wire a
        provider."""
        sample = self._latest
        if sample is None:
            return Spu8GateState(gate_open=False, volume=1.0)
        return Spu8GateState(gate_open=sample.gate_open, volume=sample.vol)


class UnitVelocityCache:
    """Holds the latest velocity snapshot with its collector receipt time."""

    def __init__(self) -> None:
        self._latest: tuple[UnitVelocitySnapshot, float] | None = None

    def push(
        self,
        snapshot: UnitVelocitySnapshot,
        *,
        received_monotonic_s: float | None = None,
    ) -> None:
        """Publish the snapshot and receipt time together for concurrent readers."""
        if received_monotonic_s is None:
            received_monotonic_s = time.monotonic()
        self._latest = (snapshot, received_monotonic_s)

    def latest(self) -> UnitVelocitySnapshot | None:
        """Return the most recently pushed snapshot, or None if empty."""
        record = self._latest
        return None if record is None else record[0]

    def latest_with_receipt(self) -> tuple[UnitVelocitySnapshot, float] | None:
        """Return the snapshot paired with its collector-local monotonic time."""
        return self._latest


class LineOfSightCache:
    """Keeps the latest player snapshot and latest one-shot wingman reply."""

    def __init__(self) -> None:
        self._latest: LineOfSightSnapshot | None = None
        self._latest_gather: GatherAnswer | None = None
        self._latest_scenery: SceneryAnswer | None = None
        self._latest_roads: RoadsAnswer | None = None
        self._latest_airbases: AirbasesAnswer | None = None

    def push_gather(self, answer: GatherAnswer) -> None:
        """Record the latest served `gather` request (WM-M12)."""
        self._latest_gather = answer

    def latest_gather(self) -> GatherAnswer | None:
        """The latest `gather` answer, or `None` before the first."""
        return self._latest_gather

    def push_scenery(self, answer: SceneryAnswer) -> None:
        """Record the latest served `scenery` request (WM-M14)."""
        self._latest_scenery = answer

    def latest_scenery(self) -> SceneryAnswer | None:
        """The latest `scenery` answer, or `None` before the first."""
        return self._latest_scenery

    def push_roads(self, answer: RoadsAnswer) -> None:
        """Record the latest served `roads` request (WM-M15)."""
        self._latest_roads = answer

    def latest_roads(self) -> RoadsAnswer | None:
        """The latest `roads` answer, or `None` before the first."""
        return self._latest_roads

    def push_airbases(self, answer: AirbasesAnswer) -> None:
        """Record the latest served `airbases` request (WM-M15)."""
        self._latest_airbases = answer

    def latest_airbases(self) -> AirbasesAnswer | None:
        """The latest `airbases` answer, or `None` before the first."""
        return self._latest_airbases

    def push(self, snapshot: LineOfSightSnapshot) -> None:
        """Record a newly-received snapshot as the current latest state."""
        previous = self._latest
        if (
            snapshot.wingman_sightlines is None
            and previous is not None
            and previous.wingman_sightlines is not None
        ):
            snapshot = replace(snapshot, wingman_sightlines=previous.wingman_sightlines)
        self._latest = snapshot

    def latest(self) -> LineOfSightSnapshot | None:
        """Return the most recently pushed snapshot, or `None` if empty."""
        return self._latest


class MissionStartCache:
    """Holds the latest `MissionStartEvent`: `push`/`latest`, since
    body-layer only cares whether `sequence` has moved since it last
    looked, not about draining a backlog of past events. Also holds the
    latest `FlightRosterState` from the same channel (WB-2):
    `push_roster`/`latest_roster`, same latest-of-one shape."""

    def __init__(self) -> None:
        self._latest: MissionStartEvent | None = None
        self._latest_roster: FlightRosterState | None = None

    def push_roster(self, state: FlightRosterState) -> None:
        """Record the latest roster or stop message."""
        self._latest_roster = state

    def latest_roster(self) -> FlightRosterState | None:
        """The latest roster or stop message, or `None` before the first."""
        return self._latest_roster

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
    """Holds the latest `WatchedArgsState` sample -- the generic continuous
    cockpit-arg readback. Same "latest of one" shape as `Spu8Cache`, plus
    `clear()` -- see the module docstring."""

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
    """Holds the latest `PayloadSample` -- the ownship loadout feed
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
    """Holds the latest `AiPilotWheelState` sample -- `run_ai_pilot_wheel`'s
    own per-frame status. Same "latest of one" shape as `SightServoCache`,
    plus `clear()` -- see the module docstring."""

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
    """Holds the latest `FlightControlState` sample --
    `flight_control.push_flight_control_state`'s own per-frame status.
    Same "latest of one" shape as `AiPilotWheelCache`, plus `clear()`."""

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
    """Holds the latest `FlightDesiredState` sample --
    `flight_desired.push_flight_desired_state`'s own per-frame status.
    Same "latest of one" shape as `FlightControlCache`, plus `clear()` --
    a stale pre-restart `fd_mode` served as this mission's `/latest` would
    race body-layer's own freshly-reset mirror and fire
    `controls_to_petrovich_edge`/`controls_to_player_edge` for a mode
    change that never happened this mission."""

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
    """Holds the latest `SightServoState` sample -- the DCS-slave servo's
    own per-frame status. Separate from `WatchedArgsCache` because the two
    feeds change at different rates (see `schema.sight_servo`)."""

    def __init__(self) -> None:
        self._latest: SightServoState | None = None

    def push(self, sample: SightServoState) -> None:
        """Record a newly-received sample as the current servo state."""
        self._latest = sample

    def latest(self) -> SightServoState | None:
        """Return the most recently pushed sample, or `None` if no
        sight-servo line has arrived yet this session."""
        return self._latest
