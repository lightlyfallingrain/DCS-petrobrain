"""HTTP client for the aircraft-layer LAN API.

Unlike the world-model seam (`perception.geometry`, in-process import), this
is a real network call -- aircraft-layer/DCS may be a different box than
body-layer. Stdlib only (`urllib.request`), consistent with
`aircraft-layer/`'s and `world-model/`'s dependency policy.

**Two failure postures.**

- **Reads (`get_*`)** return the aircraft layer's latest cached sample as a
  shallow `dict` pass-through, or `None` when the collector's cache is
  still empty -- not an error: Export.lua may not have connected, or DCS
  may not be running a mission. This client does no joining or
  interpretation; each feed's one caller resolves the typed decision
  itself (e.g. `naked_eye_source.py` joins velocity/LOS/firing per
  `unit_name`, `belief.ptt_hold.PttHoldGate` resolves PTT hold/debounce,
  `body.py`'s `_check_for_new_mission` compares mission-start `sequence`
  values, `belief.ai_pilot_wheel`/`belief.flight_control`/
  `belief.flight_authority` resolve their own status feeds).
- **Writes and commands (`trigger_petrovich_search`, `post_*`, `write_*`,
  `set_watch_args`)** raise `AircraftLayerError` on failure rather than
  swallowing it: a dropped command is a real behavioural gap the caller
  needs to know about (a search not started, a 9K113 switch silently not
  thrown, a look-direction cone gone stale, an expected-area check stuck),
  not an expected "listener absent" state. Every write is a pure
  pass-through with **no validation and no allow-list** of its own -- the
  one module above this client that knows what the values mean (e.g.
  `belief.sight_effector` for device/cmd numbers) validates them.

**Exceptions to the read posture.**

- `get_firing_latest` never returns `None`: the aircraft layer's response
  is never JSON `null` (`EmitterTracker.snapshot()`'s own docstring: there
  is no "cache empty" state distinct from "nothing is firing right now").
  It still raises `AircraftLayerError` on a transport/parse failure. Its
  `"mission_clock"` key (`{"abs_time_s", "year", "month", "day"}` or
  `null`) and `"own_weapons"` key pass through unparsed.
- `read_args` (`POST /query/read_args`) is **synchronous** -- it blocks
  until the aircraft layer's own `ArgReadBroker` round-trips a one-shot
  read through `Export.lua` (or the request times out), unlike every other
  method here, which either returns immediately from a cache or
  fires-and-forgets a command. It raises `AircraftLayerError` on any
  failure (non-200, including the aircraft layer's own `504`/`503`), **and
  re-validates the response body before returning it**: every value must
  be a finite, non-bool number, every key a decimal string in 0..4095 that
  is one of the args actually *requested*, and the whole map at most 64
  entries -- the HTTP response is still a trust boundary (a compromised
  aircraft-layer/collector dependency, or a plain bug in the forwarding
  path), and a NaN must never reach `belief.effector_engine`'s own
  `_matches` (`abs(NaN - t) < g` is `False`, which would read as "differs"
  and write).
- `get_mission_file` (`GET /mission_start/miz?key=<key>`) returns raw
  bytes, not JSON, and is the one method whose caller
  (`belief.mission_reading_client.MissionInterpreterClient`, on its own
  background thread, never the poll thread) needs the collector's two
  non-generic failure reasons: `404` (nothing cached yet) and `409` (a
  newer mission-start event has already replaced the cache). Both are
  distinct exceptions, not the ordinary `AircraftLayerError`, because the
  caller's own retry/give-up logic needs to tell them apart from a plain
  transport failure. This client enforces its own size cap on the
  response body as it streams it (the HTTP response is a trust boundary
  regardless of what `Content-Length` claims), independent of whatever cap
  the collector itself applies.

**Cockpit-arg readback** has two paths: `get_watched_args_latest` (`GET
/watched_args/latest`), the **continuous** feed -- a small
`polled.toml`-driven arg set `Export.lua` polls at its own export tick and
sends only on change, installed by `set_watch_args` (`POST
/command/watch_args`) -- and `read_args` above, the one-shot read.

**Feeds and channels with non-obvious contracts.**

- `get_sight_servo_latest`: `Export.lua`'s per-frame DCS-slave servo
  status (mode, setpoint, the mark-derived body direction when valid,
  error, stall flag) -- a separate feed from `/cockpit_switch/latest`
  because it changes every frame, a different rate class from the
  change-gated one.
- `write_sight_target`: a persistent **world** goal direction/rate
  Export.lua's own per-frame servo rate-limits toward, not a one-shot
  `cockpit_switch` write. The wire carries degrees; `Export.lua`'s servo
  converts internally.
- `get_spu8_state_latest`: read by `CrewConsole.drain_config_error` via
  `body.py`'s poll loop, which uses `gate_open` to wait until the intercom
  is up before speaking the one-shot "bad sequence file" error line.
- `get_payload_latest`: the ownship loadout (`LoGetPayloadInfo()` +
  `LoGetNameByType()`, sent only on change). Station selection, family
  identification and the "count dropped without a launch" inference are
  `belief.atgm_run`'s job.
- `write_reset` (`POST /command/reset`): body-layer's own process-start
  reset. `body.py`'s poll loop decides when to (re)send it and when it is
  confirmed; this client does no retry or confirmation logic of its own."""

from __future__ import annotations

import json
import logging
import math
import re
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Sequence
from dataclasses import dataclass
from time import monotonic
from typing import Any, Literal

logger = logging.getLogger(__name__)

_DEFAULT_TIMEOUT_S = 2.0

#: The crew poll may read LOS and send a new batch in the same tick.
_WINGMAN_SIGHTLINES_TIMEOUT_S = 0.2

#: The observational read and ACK share a tenth of the one-second crew tick.
_FIRING_RECORDS_BUDGET_S = 0.1

#: `get_mission_file`'s own size cap -- the collector's response is a
#: trust boundary independent of its own 100 MB cap (a first cut, 6x the
#: one measured sample); this client enforces the same figure rather than
#: trusting `Content-Length` or streaming without bound.
_MISSION_FILE_MAX_BYTES = 100 * 1024 * 1024

#: `get_mission_file`'s own timeout -- a `.miz` transfer over the LAN is
#: not the sub-second round trip every other call here expects, so this
#: is independent of `AircraftLayerClient.timeout_s`, not a reuse of it.
_MISSION_FILE_TIMEOUT_S = 15.0


class AircraftLayerError(RuntimeError):
    """Raised when the aircraft-layer API is unreachable, times out, or
    returns a response that isn't valid JSON."""


class MissionFileNotFound(AircraftLayerError):
    """`GET /mission_start/miz` returned `404` -- no mission file is
    cached for any key yet."""


class MissionFileStale(AircraftLayerError):
    """`GET /mission_start/miz` returned `409` -- the requested `key` no
    longer matches the collector's cached event (a newer mission start
    has replaced it). The caller's own key check means this is never
    acted on as if it were the requested mission's data."""


def _firing_number(value: object) -> bool:
    return type(value) is int or (isinstance(value, float) and math.isfinite(value))


def _firing_position(value: object) -> bool:
    return value is None or (
        isinstance(value, dict)
        and _firing_number(value.get("x"))
        and _firing_number(value.get("y"))
    )


def _valid_firing_record(record: object, initiator: str) -> bool:
    if not isinstance(record, dict):
        return False
    if not {
        "initiator",
        "initiator_position",
        "initiator_class",
        "target",
        "target_position",
        "target_class",
        "start_time",
        "end_time",
        "weapon",
        "hit",
        "ack",
    }.issubset(record):
        return False
    end = record["end_time"]
    target = record["target"]
    token = record["ack"]
    return (
        type(record["initiator"]) is int
        and str(record["initiator"]) == initiator
        and type(record["hit"]) is bool
        and (target is None or type(target) is int)
        and _firing_position(record["initiator_position"])
        and _firing_position(record["target_position"])
        and all(
            record[key] is None or isinstance(record[key], str)
            for key in ("initiator_class", "target_class", "weapon")
        )
        and _firing_number(record["start_time"])
        and (end is None or (_firing_number(end) and end >= record["start_time"]))
        and (
            token is None
            or (
                end is not None
                and isinstance(token, str)
                and len(token) == 32
                and all(c in "0123456789abcdef" for c in token)
            )
        )
    )


@dataclass(frozen=True, slots=True)
class AircraftLayerClient:
    """Thin JSON GET client for one aircraft-layer instance.

    `base_url` has no trailing slash, e.g. `"http://192.168.1.50:7791"`
    (the aircraft-layer LAN API's default port, see `aircraft-layer/src/api/
    server.py`'s `DEFAULT_PORT`)."""

    base_url: str
    timeout_s: float = _DEFAULT_TIMEOUT_S

    def get_telemetry_latest(self) -> dict[str, Any] | None:
        """`GET /telemetry/latest` -> the most recent `TelemetrySample` as a
        dict (see `aircraft-layer/src/schema/__init__.py`'s
        `TelemetrySample.to_dict`), or `None` if nothing has been received
        yet."""
        result = self._get_json("/telemetry/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /telemetry/latest, got {type(result).__name__}"
            )
        return result

    def get_world_objects_latest(self) -> dict[str, Any] | None:
        """`GET /world_objects/latest` -> the most recent world-objects
        snapshot as a dict (see `aircraft-layer/src/schema/world_objects.py`'s
        `WorldObjectsSnapshot.to_dict`), or `None` if nothing has been
        received yet."""
        result = self._get_json("/world_objects/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /world_objects/latest, got {type(result).__name__}"
            )
        return result

    def get_petrovich_indication_latest(self) -> dict[str, Any] | None:
        """`GET /petrovich_indication/latest` -> the most recent HelperAI
        indication sample as a dict (see `aircraft-layer/src/schema/
        petrovich_indication.py`'s `PetrovichIndicationSample.to_dict`,
        i.e. `{"dcs_model_time_s", "received_wall_clock_s", "fields"}` where
        `fields` is the flattened `{leaf_name: text}` record), or `None` if
        nothing has been received yet."""
        result = self._get_json("/petrovich_indication/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /petrovich_indication/latest, got {type(result).__name__}"
            )
        return result

    def get_unit_velocity_latest(self) -> dict[str, Any] | None:
        """`GET /unit_velocity/latest` -> the most recent `UnitVelocitySnapshot`
        as a dict (see `aircraft-layer/src/schema/unit_velocity.py`'s
        `UnitVelocitySnapshot.to_dict`), or `None` if nothing has been
        received yet -- same "not an error" posture as `get_world_objects_
        latest`."""
        result = self._get_json("/unit_velocity/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /unit_velocity/latest, got {type(result).__name__}"
            )
        return result

    def get_line_of_sight_latest(self) -> dict[str, Any] | None:
        """`GET /line_of_sight/latest` -> the most recent
        `LineOfSightSnapshot` as a dict (see `aircraft-layer/src/schema/
        line_of_sight.py`'s `LineOfSightSnapshot.to_dict`), or `None` if
        nothing has been received yet -- same "not an error" posture as
        `get_unit_velocity_latest`."""
        return self._get_line_of_sight_latest(self.timeout_s)

    def get_wingman_sightlines_latest(self) -> dict[str, Any] | None:
        """Read the LOS snapshot on the wingman scan's short timeout."""
        return self._get_line_of_sight_latest(_WINGMAN_SIGHTLINES_TIMEOUT_S)

    def _get_line_of_sight_latest(self, timeout_s: float) -> dict[str, Any] | None:
        result = self._get_json("/line_of_sight/latest", timeout_s=timeout_s)
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /line_of_sight/latest, got {type(result).__name__}"
            )
        return result

    def get_mission_start_latest(self) -> dict[str, Any] | None:
        """`GET /mission_start/latest` -> the most recent
        `MissionStartEvent` as a dict (see `aircraft-layer/src/schema/
        mission_start.py`'s `MissionStartEvent.to_dict`, i.e.
        `{"sequence", "qnh", "atmosphere_type", "theatre",
        "received_wall_clock_s"}`), or `None` if
        no `onSimulationStart` has fired yet this collector process's
        lifetime -- same "not an error" posture as `get_line_of_sight_
        latest`."""
        result = self._get_json("/mission_start/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /mission_start/latest, got {type(result).__name__}"
            )
        return result

    def get_flight_roster_latest(self) -> dict[str, Any] | None:
        """`GET /flight_roster/latest` -> the latest WB-2 roster or stop
        message (`aircraft-layer/src/schema/flight_roster.py`'s
        `FlightRosterState.to_dict`), or `None` before the first."""
        result = self._get_json("/flight_roster/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /flight_roster/latest, got {type(result).__name__}"
            )
        return result

    def get_firing_latest(self) -> dict[str, Any]:
        """`GET /firing/latest` -> the most recent `EmitterTracker.
        snapshot()` as a dict (`{"dcs_model_time_s", "received_wall_
        clock_s", "active", "mission_clock", "own_weapons"}` --
        `"own_weapons"` is `aircraft-layer/src/collector/firing_receiver.py`'s
        `OwnWeaponLedger.snapshot`). Never `None` -- see the module
        docstring."""
        result = self._get_json("/firing/latest")
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object from /firing/latest, got {type(result).__name__}"
            )
        return result

    def read_firing_records(self) -> dict[str, list[dict[str, Any]]]:
        """Return a validated page and attempt to acknowledge its final records."""
        path = "/firing/records"
        budget = min(self.timeout_s, _FIRING_RECORDS_BUDGET_S)
        deadline = monotonic() + budget
        result = self._get_json(path, timeout_s=budget)
        if not isinstance(result, dict):
            raise AircraftLayerError("expected firing records keyed by initiator")
        tokens: list[str] = []
        for initiator, records in result.items():
            if not isinstance(records, list):
                raise AircraftLayerError("expected a firing record list")
            for record in records:
                if not _valid_firing_record(record, initiator):
                    raise AircraftLayerError("invalid firing record")
                if record["ack"] is not None:
                    tokens.append(record["ack"])
        if tokens:
            remaining = deadline - monotonic()
            if remaining > 0:
                try:
                    self._post_json(path, {"ack": tokens}, timeout_s=remaining)
                except AircraftLayerError:
                    logger.debug("firing record acknowledgement unavailable this poll")
        return result

    def get_watched_args_latest(self) -> dict[str, Any] | None:
        """`GET /watched_args/latest` -> the most recent `WatchedArgsState`
        as a dict (see `aircraft-layer/src/schema/watched_args.py`'s
        `WatchedArgsState.to_api_dict`, i.e. `{"t", "received_wall_clock_s",
        "watch_id", "args"}`), or `None` if nothing has been received yet
        -- the continuous readback feed."""
        result = self._get_json("/watched_args/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /watched_args/latest, got {type(result).__name__}"
            )
        return result

    def set_watch_args(self, watch_id: str, args: list[int]) -> None:
        """`POST /command/watch_args` -> installs the set of args the
        continuous feed above should watch. Raises `AircraftLayerError` on any failure,
        mirroring `write_cockpit_switch` -- see the module docstring for
        why."""
        self._post_json(
            "/command/watch_args",
            {"watch_id": watch_id, "args": args},
        )

    def read_args(self, args: list[int]) -> dict[str, float]:
        """`POST /query/read_args` -> a synchronous one-shot read of
        `args`. Blocks
        until the aircraft layer's own `ArgReadBroker` round-trips the
        read through `Export.lua`, or raises `AircraftLayerError` on any
        failure (non-200, including the aircraft layer's own `504` on a
        timeout or `503` when the channel is unconfigured/busy) -- see
        the module docstring for why this call, unlike every `get_*`
        method above, both raises on failure *and* re-validates its own
        response body before returning it."""
        result = self._post_json("/query/read_args", {"args": args})
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object from /query/read_args, got {type(result).__name__}"
            )
        raw_values = result.get("values")
        if not isinstance(raw_values, dict) or len(raw_values) > 64:
            raise AircraftLayerError(
                f"'values' must be an object of at most 64 entries, got {raw_values!r}"
            )
        requested = set(args)
        validated: dict[str, float] = {}
        for key, raw in raw_values.items():
            if (
                not isinstance(key, str)
                or not re.fullmatch(r"\d{1,4}", key)
                or int(key) > 4095
                or int(key) not in requested
            ):
                raise AircraftLayerError(f"bad or unrequested arg key {key!r}")
            if (
                isinstance(raw, bool)
                or not isinstance(raw, (int, float))
                or not math.isfinite(raw)
            ):
                raise AircraftLayerError(
                    f"value for arg {key} must be a finite number, got {raw!r}"
                )
            validated[key] = float(raw)
        return validated

    def get_spu8_state_latest(self) -> dict[str, Any] | None:
        """`GET /spu8/state` -> the most recent SPU-8 intercom-panel
        reading as a dict (see `aircraft-layer/src/schema/spu8.py`'s
        `Spu8Sample.to_api_dict`, i.e. `{"t", "received_wall_clock_s",
        "net1", "ics_power", "vol", "net1_on", "ics_power_on",
        "gate_open"}`), or `None` if nothing has been received yet --
        same "not an error" posture as `get_watched_args_latest`."""
        result = self._get_json("/spu8/state")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /spu8/state, got {type(result).__name__}"
            )
        return result

    def get_ptt_state_latest(self) -> dict[str, Any] | None:
        """`GET /ptt/state` -> the pilot/operator push-to-talk trigger
        sample as a dict (see `aircraft-layer/src/schema/ptt.py`'s
        `PttSample.to_api_dict`, i.e. `{"t", "received_wall_clock_s",
        "raw", "intercom", "radio", "last_seat"}` -- `"intercom"` is
        already gated server-side), or `None` while the trigger feed is
        unavailable."""
        result = self._get_json("/ptt/state")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /ptt/state, got {type(result).__name__}"
            )
        return result

    def get_simulated_flight_frequency_hz(self) -> int | None:
        """Read the software flight channel on the radio worker."""
        state = self._get_json("/radio/state")
        transmit = state.get("transmit") if isinstance(state, dict) else None
        if not isinstance(transmit, dict) or transmit.get("radio") not in (
            "Mi-8MT simulated flight",
            "SA342 simulated flight",
        ):
            return None
        hz = transmit.get("frequency_hz")
        return hz if type(hz) is int and hz > 0 else None

    def write_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        """`POST /command/cockpit_switch` -> writes any clickable cockpit
        control (`aircraft-layer/src/collector/command_sender.py`'s
        `CommandSender.send_cockpit_switch`). Raises
        `AircraftLayerError` on any failure, mirroring
        `trigger_petrovich_search` -- see the module docstring for why."""
        self._post_json(
            "/command/cockpit_switch",
            {"device": device, "cmd": cmd, "value": value},
        )

    def write_sight_target(
        self,
        goal_az_deg: float,
        goal_el_deg: float,
        goal_rate_az_deg_s: float,
        goal_rate_el_deg_s: float,
        t_sim: float,
    ) -> None:
        """`POST /command/sight_target` -> sends the simulated sight
        head's current world goal direction, rate, and the sim time it
        was computed at, to `Export.lua`'s per-frame servo
        (`aircraft-layer/src/collector/command_sender.py`'s
        `CommandSender.send_sight_target`). Raises `AircraftLayerError` on any failure,
        mirroring `write_cockpit_switch` -- see the module docstring for
        why."""
        self._post_json(
            "/command/sight_target",
            {
                "goal_az_deg": goal_az_deg,
                "goal_el_deg": goal_el_deg,
                "goal_rate_az_deg_s": goal_rate_az_deg_s,
                "goal_rate_el_deg_s": goal_rate_el_deg_s,
                "t_sim": t_sim,
            },
        )

    def get_sight_servo_latest(self) -> dict[str, Any] | None:
        """`GET /sight_servo/latest` -> the most recent DCS-slave servo
        status (see `aircraft-layer/src/schema/sight_servo.py`'s
        `SightServoState.to_api_dict`), or `None` if nothing has been
        received yet -- the "not an error" posture of every `get_*`
        here."""
        result = self._get_json("/sight_servo/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /sight_servo/latest, got {type(result).__name__}"
            )
        return result

    def get_payload_latest(self) -> dict[str, Any] | None:
        """`GET /payload/latest` -> the most recent ownship loadout (see
        `aircraft-layer/src/schema/payload.py`'s `PayloadSample.
        to_api_dict`, i.e. `{"t", "received_wall_clock_s",
        "current_station", "stations"}`), or `None` if nothing has been
        received yet -- same "not an error" posture as `get_sight_servo_
        latest`."""
        result = self._get_json("/payload/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /payload/latest, got {type(result).__name__}"
            )
        return result

    def get_ai_pilot_wheel_latest(self) -> dict[str, Any] | None:
        """`GET /ai_pilot_wheel/latest` -> the most recent AI-pilot-wheel
        status (see `aircraft-layer/src/schema/ai_pilot_wheel.py`'s
        `AiPilotWheelState.to_api_dict`), or `None` if nothing has been
        received yet -- same "not an error" posture as `get_sight_servo_
        latest`. `belief.ai_pilot_wheel.advance_parked_flight_state` is the one
        caller, resolving the typed `ParkedFlightState` itself -- this
        client does no interpretation, same division of labour every
        other `get_*` method here already has."""
        result = self._get_json("/ai_pilot_wheel/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                "expected a JSON object or null from /ai_pilot_wheel/latest, "
                f"got {type(result).__name__}"
            )
        return result

    def write_ai_pilot_goal(
        self,
        goal_seq: int,
        param: Literal["heading", "altitude", "speed"] | None,
        heading_target_deg: float | None,
        altitude_target_m: float | None,
        altitude_target_ref: Literal["radar", "barometric"] | None,
        speed_target_kmh: float | None,
        hvrt_direction: Literal["left", "right", "forward", "back"] | None,
        hvrt_step: Literal["up", "down"] | None = None,
        cbtm_action: (
            Literal[
                "align", "align_for_launch", "break_left", "break_right", "break_away"
            ]
            | None
        ) = None,
        cbtm_seq: int | None = None,
        wake: bool = False,
    ) -> None:
        """`POST /command/ai_pilot_goal` -> sends mode 2's goal channel
        message to `Export.lua`'s per-frame nudge loop (`aircraft-layer/src/collector/command_
        sender.py`'s `CommandSender.send_ai_pilot_goal`). Raises
        `AircraftLayerError` on any failure, mirroring `write_sight_
        target`/`write_cockpit_switch` -- see the module docstring for
        why. `belief.ai_pilot_wheel`'s own `decide_ai_pilot_wheel` is
        what decides *when* to call this (on a `goal_seq` change); this
        client is a pure pass-through, same division of labour every
        other `write_*` method here already has.

        `hvrt_step` is a one-shot trigger (see `CommandSender.send_
        ai_pilot_goal`'s own docstring), so `body.py`'s own call site
        must bump `goal_seq` on every call that carries one, even if
        nothing else changed -- `Export.lua` acts on it exactly once per
        distinct `goal_seq`.

        `cbtm_action`/`cbtm_seq` are sibling one-shot fields for the CBTM
        channel -- same message, its own distinct sequence space, same "act once per
        distinct seq" contract as `hvrt_step`.

        `wake` (`docs/acceptance/2026-11-27-mode2-recovery-feedback.md`)
        marks the message as a recovery-from-align-for-
        launch goal: ED's AI pilot only reacts to a *change* of its
        displayed set altitude/speed, so a recovery target that already
        equals what the overlay shows would otherwise settle with zero
        presses and never wake the AI up. `body._apply_ai_pilot_wheel_goal`
        is the one caller that ever passes `True` -- exactly while
        `ParkedFlightState.align_phase == "recovering"` -- so an ordinary
        voice goal that happens to match the held value stays a
        no-op when already there. `Export.lua`'s own goal ticks
        are what actually decide and bound the one-step kick; this client
        only carries the flag."""
        self._post_json(
            "/command/ai_pilot_goal",
            {
                "goal_seq": goal_seq,
                "param": param,
                "heading_target_deg": heading_target_deg,
                "altitude_target_m": altitude_target_m,
                "altitude_target_ref": altitude_target_ref,
                "speed_target_kmh": speed_target_kmh,
                "hvrt_direction": hvrt_direction,
                "hvrt_step": hvrt_step,
                "cbtm_action": cbtm_action,
                "cbtm_seq": cbtm_seq,
                "wake": wake,
            },
        )

    def get_flight_control_latest(self) -> dict[str, Any] | None:
        """`GET /flight_control/latest` -> the most recent flight-control
        status (see `aircraft-layer/src/schema/flight_control.py`'s
        `FlightControlState.to_api_dict`), or `None` if nothing has been
        received yet -- same "not an error" posture as `get_ai_pilot_
        wheel_latest`. `belief.flight_control.
        advance_flight_control_state` is the one caller, resolving the
        typed `FlightControlState` itself -- this client does no
        interpretation, same division of labour every other `get_*`
        method here already has."""
        result = self._get_json("/flight_control/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                "expected a JSON object or null from /flight_control/latest, "
                f"got {type(result).__name__}"
            )
        return result

    def get_flight_desired_latest(self) -> dict[str, Any] | None:
        """`GET /flight_desired/latest` -> the most recent flight-
        desired/mode-authority status (see `aircraft-layer/src/schema/
        flight_desired.py`'s `FlightDesiredState.to_api_dict`), or
        `None` if nothing has been received yet -- same "not an error"
        posture as `get_flight_control_latest`. `belief.
        flight_authority.advance_flight_authority` is the one caller;
        this client does no interpretation."""
        result = self._get_json("/flight_desired/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                "expected a JSON object or null from /flight_desired/latest, "
                f"got {type(result).__name__}"
            )
        return result

    def write_flight_lease(
        self, epoch: int, limits: dict[str, float], terrain: str = ""
    ) -> None:
        """`POST /command/flight_lease` -> the unnumbered flight lease.
        Sent every poll while the aircraft layer is up (`body.py`'s own
        `_apply_flight_control`), so `Export.lua` can self-arm on a park
        edge without body-layer ever stating the mode. `terrain` is the newest
        answered grid, `belief.terrain_ahead.build_terrain_relay`'s own
        encoding, or `""` ("nothing to relay this poll"). Raises
        `AircraftLayerError` on any failure -- see the module docstring
        for why."""
        self._post_json(
            "/command/flight_lease",
            {"epoch": epoch, "limits": limits, "terrain": terrain},
        )

    def write_flight(
        self,
        epoch: int,
        seq: int,
        until: float,
        kind: str,
        fields: dict[str, object],
    ) -> None:
        """`POST /command/flight` -> the one numbered flight channel.
        Raises `AircraftLayerError` on any failure,
        mirroring `write_ai_pilot_goal`/`write_sight_target` -- see the
        module docstring for why. `belief.flight_authority`'s request
        queue/`body.py`'s `_apply_flight_requests` decide *when* to call
        this; this client is a pure pass-through, same division of
        labour every other `write_*` method here already has.

        **This call's own success means only "sent", never "accepted"**
        -- whether `Export.lua` actually applied the request rides the
        next `GET /flight_desired/latest` poll's own `fd_acks` ring,
        which the caller matches separately."""
        body: dict[str, object] = {
            "epoch": epoch,
            "seq": seq,
            "until": until,
            "kind": kind,
        }
        body.update(fields)
        self._post_json("/command/flight", body)

    def write_reset(self, epoch: int) -> None:
        """`POST /command/reset` -> body-layer's own process-start reset
        (`docs/acceptance/2026-11-20-sortie-feedback.md`): `Export.lua`'s `commands.lua` dispatches it to every seq-carrying
        channel's own `reset(epoch)` (`flight_control`/`ai_pilot_
        wheel`), each of which echoes `epoch` back on its own status line
        (`fc_reset_epoch`/`apw_reset_epoch`) so `body.py`'s own poll loop
        can confirm it landed before sending anything that carries a
        `seq`. Raises `AircraftLayerError` on any failure, mirroring
        `write_ai_pilot_goal` -- a dropped reset
        is exactly the "keep retrying" signal the caller's own bounded
        resend loop needs, not a state to swallow."""
        self._post_json("/command/reset", {"epoch": epoch})

    def post_look_direction(self, hour: int, fov_half_deg: int) -> None:
        """`POST /command/look_direction` -> pushes the currently-commanded
        look-direction wedge (`aircraft-layer/src/collector/command_sender.
        LookDirectionSender`). Raises
        `AircraftLayerError` on any failure -- see the module docstring for
        why this call, unlike the `get_*` methods above, does not swallow
        failure."""
        self._post_json(
            "/command/look_direction",
            {"hour": hour, "fov_half_deg": fov_half_deg},
        )

    def post_probe_points(self, seq: int, points: Sequence[tuple[int, int]]) -> None:
        """`POST /command/probe_points` -> pushes the currently-open
        expected-area check(s)' own probe points (`aircraft-layer/src/
        collector/command_sender.LookDirectionSender.send_probe_points`).
        `belief.expected_area`
        is the one caller; `points=[]` clears (the Hook's own "N = 0
        clears" contract). Same raise-on-failure posture as `post_look_
        direction` above -- a dropped probe push leaves an open check
        silently stuck, which `belief.expected_area`'s fail-closed contract
        must be able to see rather than guess past."""
        self._post_json(
            "/command/probe_points",
            {"seq": seq, "points": [list(point) for point in points]},
        )

    def post_terrain_points(self, seq: int, points: Sequence[tuple[int, int]]) -> None:
        """`POST /command/terrain_points` -> pushes the current poll's
        terrain grid (`aircraft-layer/src/collector/command_sender.
        LookDirectionSender.send_terrain_points`, a sibling op on the
        same mechanism as `post_probe_points` above). `belief.body`
        (via `belief.terrain_ahead.compose_terrain_grid`) is the one
        caller, every poll. Same raise-on-failure posture as `post_
        probe_points` -- a dropped push leaves the law without a fresh
        grid for this poll, which `terrain_max_age_s` already degrades
        gracefully from."""
        self._post_json(
            "/command/terrain_points",
            {"seq": seq, "points": [list(point) for point in points]},
        )

    def post_wingman_sightlines(
        self,
        request_id: int,
        rays: Sequence[tuple[float, float, float, float, float, float]],
    ) -> None:
        """Request a batch of simulated wingman LOS verdicts."""
        self._post_json(
            "/command/wingman_sightlines",
            {"request_id": request_id, "rays": rays},
            timeout_s=_WINGMAN_SIGHTLINES_TIMEOUT_S,
        )

    def post_cover_me(self) -> None:
        """Submit one flight-wide stock DCS Cover Me shortcut request."""
        self._post_json("/command/cover_me", {})

    def post_wingman_goal(self, message: dict[str, object]) -> None:
        """`POST /command/wingman` -> one WB-3 wingbrain goal
        (`aircraft-layer/src/schema/wingman_command.py`) to the mission-start
        Hook. Raises `AircraftLayerError` on any failure; the wingbrain
        resends next tick."""
        self._post_json("/command/wingman", message)

    def post_screen_message(self, text: str) -> None:
        """`POST /command/message` -> one DCS on-screen text message
        (BL-B182, `aircraft-layer/src/schema/screen_message.py`) through
        the mission-start Hook. Raises `AircraftLayerError` on any
        failure."""
        self._post_json("/command/message", {"text": text})

    def get_petrovich_wheel_latest(self) -> dict[str, Any] | None:
        """`GET /petrovich_wheel/latest` -> the most recent
        `list_indication(10)` (Petrovich's AI-Wheel state) sample as a dict
        (see `aircraft-layer/src/schema/petrovich_wheel.py`'s
        `PetrovichWheelSample.to_dict`, the same
        `{dcs_model_time_s, received_wall_clock_s, fields}` shape as
        `get_petrovich_indication_latest`), or `None` if nothing has been
        received yet."""
        result = self._get_json("/petrovich_wheel/latest")
        if result is None:
            return None
        if not isinstance(result, dict):
            raise AircraftLayerError(
                f"expected a JSON object or null from /petrovich_wheel/latest, got {type(result).__name__}"
            )
        return result

    def trigger_petrovich_search(self, mode: Literal["forward", "boresight"]) -> None:
        """`POST /command/petrovich_search` -> drives Petrovich's AI Wheel
        to start a search (`aircraft-layer/src/collector/command_sender.py`):
        `"forward"` for `SRCH FWD` (long press), `"boresight"` for
        `SRCH BRST` (short press). Raises `AircraftLayerError` on any
        failure -- **not** the `get_*` methods'
        swallow-and-return-`None` posture, since a dropped search command is
        a real behavioral gap the caller needs to know about (see the
        module docstring)."""
        self._post_json("/command/petrovich_search", {"mode": mode})

    def get_mission_file(self, key: str) -> bytes:
        """`GET /mission_start/miz?key=<key>` -> the cached temp-copy
        `.miz` bytes for `key`. Raises `MissionFileNotFound`
        on a `404` (nothing cached), `MissionFileStale` on a `409` (a
        newer mission-start event already replaced the cache), or plain
        `AircraftLayerError` on any other transport failure -- see the
        module docstring. `belief.mission_reading_client.
        MissionInterpreterClient` is the one caller, on its own
        background thread; this client does no retry of its own."""
        url = f"{self.base_url}/mission_start/miz?key={urllib.parse.quote(key)}"
        try:
            with urllib.request.urlopen(
                url, timeout=_MISSION_FILE_TIMEOUT_S
            ) as response:
                body: bytes = response.read(_MISSION_FILE_MAX_BYTES + 1)
        except urllib.error.HTTPError as exc:
            if exc.code == 404:
                raise MissionFileNotFound(
                    f"no mission file cached for key {key!r}"
                ) from exc
            if exc.code == 409:
                raise MissionFileStale(
                    f"key {key!r} no longer matches the collector's cached event"
                ) from exc
            raise AircraftLayerError(f"request to {url} failed: {exc}") from exc
        except (urllib.error.URLError, OSError) as exc:
            raise AircraftLayerError(f"request to {url} failed: {exc}") from exc
        if len(body) > _MISSION_FILE_MAX_BYTES:
            raise AircraftLayerError(
                f"mission file at {url} exceeded {_MISSION_FILE_MAX_BYTES} bytes"
            )
        return body

    def _get_json(self, path: str, *, timeout_s: float | None = None) -> Any:
        url = f"{self.base_url}{path}"
        try:
            with urllib.request.urlopen(
                url, timeout=self.timeout_s if timeout_s is None else timeout_s
            ) as response:
                body = response.read()
        except (urllib.error.URLError, OSError) as exc:
            raise AircraftLayerError(f"request to {url} failed: {exc}") from exc
        try:
            return json.loads(body)
        except json.JSONDecodeError as exc:
            raise AircraftLayerError(f"invalid JSON from {url}: {exc}") from exc

    def _post_json(
        self, path: str, body: dict[str, Any], *, timeout_s: float | None = None
    ) -> Any:
        url = f"{self.base_url}{path}"
        data = json.dumps(body).encode("utf-8")
        request = urllib.request.Request(
            url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(
                request, timeout=self.timeout_s if timeout_s is None else timeout_s
            ) as response:
                response_body = response.read()
        except (urllib.error.URLError, OSError) as exc:
            raise AircraftLayerError(f"request to {url} failed: {exc}") from exc
        if not response_body:
            return None
        try:
            return json.loads(response_body)
        except json.JSONDecodeError as exc:
            raise AircraftLayerError(f"invalid JSON from {url}: {exc}") from exc
