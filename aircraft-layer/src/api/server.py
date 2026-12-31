"""Mac-facing LAN API over the collector's cached state and write channels.

Unlike `collector.server.CollectorServer` (loopback-only, the Export.lua
push hop), this server is LAN-reachable by design — it's the hop the
body/brain process polls over the network.

**`/latest`-style reads** answer the most recent cached value as JSON, or
JSON `null` when nothing has arrived yet (not an error — Export.lua or a
Hook may not have sent anything). Raw values only; interpretation is
body-layer's job.

- `GET /telemetry/latest`, `GET /world_objects/latest` (`LoGetWorldObjects`),
  `GET /petrovich_indication/latest` (parsed `list_indication(6)`
  `{leaf_name: text}` fields), `GET /petrovich_wheel/latest`
  (`list_indication(10)`, AI-Wheel state).
- `GET /ptt/state` -- the push-to-talk trigger, `null` before it has moved.
  A pure, idempotent read of a *state*, not a queue: the capture process
  polls it tens of times a second and must never consume anything by
  asking. **The served `"intercom"` field is gated by the SPU-8 switches**
  (`_handle_ptt_state`); `"radio"` is untouched.
- `GET /spu8/state` -- the SPU-8 intercom panel (pilot NET-1, co-pilot ICS
  power, volume).
- `GET /unit_velocity/latest`, `GET /line_of_sight/latest` -- **separate
  endpoints from `/world_objects/latest`, not merged into it**: merging
  would mean either holding a world-objects snapshot back until a matching
  snapshot arrives, or emitting one timestamp for feeds whose sim-clock
  stamps genuinely differ (5 Hz vs. 1 Hz polls) -- destroying the
  provenance the dual-clock schema exists to preserve. The join (by
  `unit_name`, within a skew bound) is body-layer's job.
- `GET /mission_start/latest` -- body-layer compares `sequence` against the
  last value it saw to detect a genuine mission (re)start; this endpoint
  does no comparison of its own.
- `GET /flight_roster/latest` -- the latest WB-2 roster or stop message
  from the mission-start channel (`schema.flight_roster`), `null` before
  the first; body-layer decides whether it is current.
- `GET /mission_start/miz?key=<key>` -- the current mission-start event's
  **cached temp-copy bytes**, `application/zip`. `400` if `key` is
  missing/empty; `404` if no mission file is cached (no event yet, or the
  event's own file failed to read/validate); `409` if `key` does not match
  the current event's key (a newer event has replaced the cache).
- `GET /firing/latest` -- `collector.firing_receiver.EmitterTracker.
  snapshot()`: `{"dcs_model_time_s", "received_wall_clock_s", "active":
  {unit_name: {"kind", "since_sim", "targets_ownship"}}, "mission_clock":
  {"abs_time_s", "year", "month", "day"} | null, "own_weapons": ...}`.
  Never JSON `null`: there is no "cache empty" state distinct from
  "nothing is firing right now". `mission_clock` is `null` whenever the
  most recent poll's own read was unavailable. The optional
  `firing_records_available` flag signals an available raw record page.
- `GET /firing/records` returns a bounded page keyed by initiator ID.
  `POST /firing/records` with `{"ack": [...tokens...]}` releases the
  acknowledged final records. Repeated acknowledgements are safe.
- `GET /watched_args/latest` -- the continuous cockpit-arg readback (a
  small, `polled.toml`-driven set `Export.lua` polls at 5 Hz and sends on
  change).
- `GET /sight_servo/latest`, `GET /payload/latest`,
  `GET /ai_pilot_wheel/latest`, `GET /flight_control/latest`,
  `GET /flight_desired/latest` -- the matching `schema` status lines.

**Writes** forward to a sender and answer `200 {"ok": true}` on an
"attempted the call" contract: `200` means the datagram was handed to the
OS, never that DCS acted on it (confirmation rides the matching status
feed). Every write does shape validation only -- generous sanity bounds
against a malformed or hostile LAN body; the receiving side (Export.lua or
the Hook) validates again. `400 {"error": ...}` on a bad body; `503` if the
server was built without the needed sender; a send failure propagates as
`500` (a dropped command is a real behavioural gap, not a display line to
swallow) -- except the audio paths, below.

- `POST /command/petrovich_search` `{"mode": "forward"|"boresight"}` --
  Petrovich's AI Wheel search.
- `POST /audio/play` `{"audio_b64", "urgent", "correlation_id"?}` -- queues
  the WAV for playback on this (Windows) box. Never `500`: playback is
  best-effort display-equivalent output, `play_audio` never raises.
- `POST /audio/stop` -- clears the queue and stops playback without
  enqueueing anything, so a stop request can be silent. Never `500`.
- `POST /command/look_direction` `{"hour": 0..11, "fov_half_deg": 5..180}`
  -- to the LOS Hook script's own listener (not Export.lua's).
- `POST /command/probe_points`, `POST /command/terrain_points` -- sibling
  ops on the LOS Hook listener.
- `POST /command/gather` `{"seq", "runs"}` -- world-model's world data
  gathering request (`schema.gather`), another op on the LOS Hook
  listener; the answer is `GET /gather/latest`.
- `POST /command/scenery` `{"seq", "x0", "y0", "z0", "x1", "y1", "z1"}` -- world-model's
  scenery search in one box (`schema.scenery`, WM-M14); the answer is
  `GET /scenery/latest`.
- `POST /command/roads` `{"seq", "runs"}` -- road snapping on `gather`'s
  lattice runs (`schema.roads_airbases`, WM-M15); the answer is
  `GET /roads/latest`.
- `POST /command/airbases` `{"seq"}` -- `world.getAirbases()` once
  (WM-M15); the answer is `GET /airbases/latest`.
- `GET /dcs_files/` -- `{"terrains": [...]}`, the installed terrain
  folders (WM-M17). `GET /dcs_files/<theatre>/towns.lua` (named places) and
  `beacons.lua` (navaids, WM-M15) -- read from the DCS install
  (`collector.dcs_files`, read-only), with an `ETag`; `304` when
  `If-None-Match` names it; `404` when not served or missing, `503`
  without `--dcs-install`.
- `POST /command/wingman` -- one WB-3 wingman goal (`schema.wingman_command`)
  to the mission-start Hook's listener.
- `POST /command/message` `{"text"}` -- one DCS on-screen text message
  (BL-B182, `schema.screen_message`) to the same listener.
- `POST /command/cover_me` `{}` -- submits the stock flight-wide DCS Cover Me shortcut.
- `POST /command/cockpit_switch` `{"device", "cmd", "value"}` -- writes *any*
  clickable cockpit control; **no allow-list**, by user direction (see
  `aircraft-layer/CLAUDE.md`'s "What this is" section).
- `POST /command/watch_args` `{"watch_id", "args"}` -- installs the watched
  set whole, never merging.
- `POST /query/read_args` `{"args"}` -- the one **synchronous** endpoint:
  blocks this HTTP worker thread until `Export.lua`'s TCP reply arrives or
  `collector.arg_read_broker.ARG_READ_TIMEOUT_S` elapses, so `200` means
  the values were actually read. `503` also when
  `MAX_OUTSTANDING_READS` reads are in flight; `504` on timeout.
- `POST /command/sight_target` -- a **persistent** world goal `Export.lua`'s
  per-frame servo rate-limits toward. `t_sim` is bounded like the angles:
  it feeds `Export.lua`'s own `clamp(t - t_sim, 0, cap)` directly.
- `POST /command/ai_pilot_goal` -- mode 2's goal channel; `hvrt_step`/
  `cbtm_action` are one-shot triggers acted on once per distinct seq (see
  `CommandSender.send_ai_pilot_goal`).
- `POST /command/flight` -- the one numbered flight channel. **"Sent",
  never "accepted"**: whether `Export.lua` applied it rides the next
  `GET /flight_desired/latest` poll's `fd_acks` ring. `flight_desired.
  handle_flight_command` checks every bound again and refuses the whole
  request on any violation (an ack reason, not a dropped message).
- `POST /command/flight_lease` -- the unnumbered lease, with `limits` and an
  optional relayed `terrain` grid.
- `POST /command/reset` `{"epoch"}` -- body-layer's process-start reset,
  dispatched to every seq-carrying channel's own `reset(epoch)` and echoed
  back on its status line (`fc_reset_epoch`/`apw_reset_epoch`) so
  body-layer can confirm it landed before sending anything with a `seq`.

No delta-query (`since`) endpoints: a receipt-time cursor reports paused,
motionless samples as "new", and consumers poll `/latest` as often as they
need.

Runs `http.server.ThreadingHTTPServer` (stdlib only) in the same process as
`CollectorServer`, sharing its caches — see `collector.__main__`.
"""

from __future__ import annotations

import base64
import binascii
import json
import logging
import math
import re
import time
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import TracebackType
from typing import Any, Self
from urllib.parse import parse_qs, urlparse

from api import debug_routes
from collector.arg_read_broker import (
    ArgReadBroker,
    ArgReadBrokerBusy,
    ArgReadTimeout,
)
from collector.audio_sender import AudioPlaybackSender
from collector.cache import (
    AiPilotWheelCache,
    FlightControlCache,
    FlightDesiredCache,
    LineOfSightCache,
    MissionStartCache,
    PayloadCache,
    PetrovichIndicationCache,
    PetrovichWheelCache,
    PttCache,
    SightServoCache,
    Spu8Cache,
    TelemetryCache,
    UnitVelocityCache,
    WatchedArgsCache,
    WorldObjectsCache,
)
from collector.command_sender import (
    CommandSender,
    CommandSendError,
    LookDirectionSender,
    SearchMode,
    WingmanSender,
)
from collector.dcs_files import (
    DcsFileUnavailable,
    list_terrains,
    read_terrain_file,
    terrain_file_etag,
)
from collector.debug_buffer import DebugBuffer
from collector.firing_receiver import EmitterTracker
from collector.firing_records import PAGE_SIZE as FIRING_RECORDS_PAGE_SIZE
from collector.mission_file import MissionFileCache
from collector.radio_cache import RadioCache
from schema import MAX_WATCHED_ARG_NUMBER, MAX_WATCHED_ARGS
from schema.gather import GatherRequestError, validate_gather_request
from schema.line_of_sight import (
    MAX_PROBE_POINTS,
    MAX_TERRAIN_POINTS,
    MAX_WINGMAN_RAYS,
    WINGMAN_RAY_COORD_MAX,
    WINGMAN_RAY_MAX_ID,
)
from schema.roads_airbases import AirbasesRequestError, validate_airbases_request
from schema.scenery import SceneryRequestError, validate_scenery_request
from schema.screen_message import ScreenMessageError, parse_screen_message
from schema.wingman_command import WingmanCommandError, parse_wingman_command

logger = logging.getLogger(__name__)

#: LAN-facing by design, unlike `collector.server.DEFAULT_HOST`.
DEFAULT_HOST = "0.0.0.0"
DEFAULT_PORT = 7791

_TELEMETRY_LATEST_PATH = "/telemetry/latest"
_WORLD_OBJECTS_LATEST_PATH = "/world_objects/latest"
_UNIT_VELOCITY_LATEST_PATH = "/unit_velocity/latest"
_LINE_OF_SIGHT_LATEST_PATH = "/line_of_sight/latest"
_GATHER_LATEST_PATH = "/gather/latest"
_SCENERY_LATEST_PATH = "/scenery/latest"
_ROADS_LATEST_PATH = "/roads/latest"
_AIRBASES_LATEST_PATH = "/airbases/latest"
_DCS_FILES_PREFIX = "/dcs_files/"
_MISSION_START_LATEST_PATH = "/mission_start/latest"
_MISSION_START_MIZ_PATH = "/mission_start/miz"
_FLIGHT_ROSTER_LATEST_PATH = "/flight_roster/latest"
_FIRING_LATEST_PATH = "/firing/latest"
_FIRING_RECORDS_PATH = "/firing/records"
_PTT_STATE_PATH = "/ptt/state"
_SPU8_STATE_PATH = "/spu8/state"
_WATCHED_ARGS_LATEST_PATH = "/watched_args/latest"
_SIGHT_SERVO_LATEST_PATH = "/sight_servo/latest"
_PAYLOAD_LATEST_PATH = "/payload/latest"
_AI_PILOT_WHEEL_LATEST_PATH = "/ai_pilot_wheel/latest"
_FLIGHT_CONTROL_LATEST_PATH = "/flight_control/latest"
_FLIGHT_DESIRED_LATEST_PATH = "/flight_desired/latest"
_COMMAND_FLIGHT_PATH = "/command/flight"
_COMMAND_FLIGHT_LEASE_PATH = "/command/flight_lease"
_PETROVICH_INDICATION_LATEST_PATH = "/petrovich_indication/latest"
_PETROVICH_WHEEL_LATEST_PATH = "/petrovich_wheel/latest"
_COMMAND_PETROVICH_SEARCH_PATH = "/command/petrovich_search"
_COMMAND_LOOK_DIRECTION_PATH = "/command/look_direction"
_COMMAND_PROBE_POINTS_PATH = "/command/probe_points"
_COMMAND_TERRAIN_POINTS_PATH = "/command/terrain_points"
_COMMAND_GATHER_PATH = "/command/gather"
#: 32 runs of three 6-digit integers fit in well under 2 KiB.
_GATHER_MAX_BODY_BYTES = 4096
_COMMAND_SCENERY_PATH = "/command/scenery"
_COMMAND_ROADS_PATH = "/command/roads"
_COMMAND_AIRBASES_PATH = "/command/airbases"
_AIRBASES_MAX_BODY_BYTES = 256
_SCENERY_MAX_BODY_BYTES = 1024
_COMMAND_WINGMAN_SIGHTLINES_PATH = "/command/wingman_sightlines"
_COMMAND_COVER_ME_PATH = "/command/cover_me"
_COMMAND_COCKPIT_SWITCH_PATH = "/command/cockpit_switch"
_COMMAND_WATCH_ARGS_PATH = "/command/watch_args"
_QUERY_READ_ARGS_PATH = "/query/read_args"
_COMMAND_SIGHT_TARGET_PATH = "/command/sight_target"
_COMMAND_AI_PILOT_GOAL_PATH = "/command/ai_pilot_goal"
_COMMAND_RESET_PATH = "/command/reset"
_COMMAND_WINGMAN_PATH = "/command/wingman"
_COMMAND_MESSAGE_PATH = "/command/message"
_AUDIO_PLAY_PATH = "/audio/play"
_AUDIO_STOP_PATH = "/audio/stop"

#: `SearchMode`'s two valid wire values -- checked against the request
#: body's `mode` field before forwarding to `CommandSender.send_command`.
_VALID_SEARCH_MODES: tuple[SearchMode, ...] = ("forward", "boresight")

#: `POST /command/look_direction`'s own range validation -- the
#: collector-side layer of the three-deep defense (body-layer -> collector
#: -> Hook). `0..11` is an o'clock hour (`perception.gaze`'s own
#: granularity on the body-layer side); `5..180` degrees half-angle is the
#: Hook's own accepted range, 180 being the honest full-circle ceiling,
#: never a fallback.
_LOOK_DIRECTION_HOUR_MIN = 0
_LOOK_DIRECTION_HOUR_MAX = 11
_LOOK_DIRECTION_FOV_MIN_DEG = 5
_LOOK_DIRECTION_FOV_MAX_DEG = 180

#: `POST /command/probe_points`'s own validation -- the collector-side layer
#: of the same three-deep defense `_LOOK_DIRECTION_*` above documents.
#: `MAX_PROBE_POINTS` and the coordinate bound both match
#: `schema.line_of_sight`'s own declarations and the Hook's
#: `SET_PROBES_TEMPLATE`/`_safeClampInt` pair exactly -- a mismatch here
#: would validate a shape the Hook then silently reclamps differently.
_PROBE_POINTS_MAX_POINTS = MAX_PROBE_POINTS
_PROBE_POINTS_COORD_ABS_MAX = 2_000_000
_PROBE_POINTS_SEQ_MAX = 2**31 - 1

#: `POST /command/terrain_points`'s own validation -- a sibling op of
#: `probe_points` above, same three-deep-defense posture and the same
#: coordinate/seq bounds (the Hook's own `_safeClampInt` reuses the
#: identical constants under its own names).
_TERRAIN_POINTS_MAX_POINTS = MAX_TERRAIN_POINTS
_TERRAIN_POINTS_COORD_ABS_MAX = 2_000_000
_TERRAIN_POINTS_SEQ_MAX = 2**31 - 1

#: The `flight_lease`'s own optional `terrain` relay field: `"<seq>|x,z,h;
#: x,z,h;..."`, body-layer's own encoding of the newest answered grid.
#: This pattern only bounds the string's SHAPE (total length,
#: digit-grouping); `_terrain_relay_passes_bounds` below enforces the
#: point count and that every coordinate/height is a finite number within
#: `_TERRAIN_POINTS_COORD_ABS_MAX`.
_TERRAIN_RELAY_MAX_LEN = 4096
_TERRAIN_RELAY_PATTERN = re.compile(
    r"^-?\d+\|(-?\d+(\.\d+)?,-?\d+(\.\d+)?,-?\d+(\.\d+)?)"
    r"(;-?\d+(\.\d+)?,-?\d+(\.\d+)?,-?\d+(\.\d+)?)*$"
)


def _terrain_relay_passes_bounds(raw: str) -> bool:
    """The shape regex/length cap above bounds the STRING, not the numbers
    or the point count inside it: a long run of digits is a valid decimal
    literal under the regex but overflows IEEE-754 double parsing to
    `+-math.huge` on the Lua side, and the regex places no limit on how
    many `;`-separated entries the string carries (up to ~680 within the
    4096-char cap, against `_TERRAIN_POINTS_MAX_POINTS`, 32). Checked here
    as a second, independent layer -- `flight_control.lua`'s own
    `parse_terrain_relay` applies the identical bounds. Only ever called
    after the shape regex already matched, so this never needs to
    re-derive the grammar -- just reject on count/magnitude."""
    _, _, rest = raw.partition("|")
    entries = rest.split(";") if rest else []
    if len(entries) > _TERRAIN_POINTS_MAX_POINTS:
        return False
    for entry in entries:
        x_str, _, remainder = entry.partition(",")
        z_str, _, h_str = remainder.partition(",")
        try:
            x, z, h = float(x_str), float(z_str), float(h_str)
        except ValueError:
            return False
        if not (math.isfinite(x) and math.isfinite(z) and math.isfinite(h)):
            return False
        if (
            abs(x) > _TERRAIN_POINTS_COORD_ABS_MAX
            or abs(z) > _TERRAIN_POINTS_COORD_ABS_MAX
        ):
            return False
    return True


#: `/audio/play`'s optional `correlation_id` field -- the capture side
#: mints a fixed ~12-char id, so a generous cap costs nothing and forecloses
#: an attacker-controlled LAN peer growing this process's own playback log
#: without bound (same value as audio-adapter's own copy in `server.py` --
#: duplicated rather than imported, module independence).
_MAX_CORRELATION_ID_LEN = 128

#: `/command/sight_target`'s own clamps -- `az`/`el`/`rate` are generous
#: bounds well past the sight's own physical envelope (±60 deg az, +20/-15
#: deg el) and a sane slew rate, costing nothing real since Export.lua's
#: own setpoint only ever *approaches* an out-of-range goal, never jumps to
#: it, and DCS's own mechanical stops bound the head's real position
#: regardless. `_SIGHT_TARGET_TSIM_BOUND` matters more: `t_sim` feeds
#: `Export.lua`'s own `clamp(t - t_sim, 0, cap)` directly, so an unbounded
#: value there is as dangerous as an unbounded angle -- a day's worth of
#: seconds is generous headroom past any real `LoGetModelTime()` value.
_SIGHT_TARGET_AZ_BOUND = 360.0
_SIGHT_TARGET_EL_BOUND = 90.0
_SIGHT_TARGET_RATE_BOUND = 30.0
_SIGHT_TARGET_TSIM_BOUND = 86400.0

#: `/command/watch_args`'s own `watch_id` validation -- matches
#: `Export.lua`'s own `[%w_]{1,16}` bound on the wire.
_WATCH_ID_RE = re.compile(r"^[A-Za-z0-9_]{1,16}$")

#: `/command/ai_pilot_goal`'s own bounds -- shape validation only, same
#: division of labour as `/command/sight_target`'s own clamps: real
#: cockpit limits are enforced by `Export.lua`/DCS itself, these are
#: generous sanity bounds against a malformed or hostile body on the LAN.
_AI_PILOT_GOAL_SEQ_MAX = 2**31 - 1
_AI_PILOT_GOAL_HEADING_MIN_DEG = 0.0
_AI_PILOT_GOAL_HEADING_MAX_DEG = 360.0
#: Metres, either reference -- generous past any altitude this airframe
#: will ever fly (a few km AGL/MSL at most), well short of overflow.
_AI_PILOT_GOAL_ALTITUDE_MIN_M = -500.0
_AI_PILOT_GOAL_ALTITUDE_MAX_M = 20_000.0
#: km/h IAS -- generous headroom above body-layer's own `AI_PILOT_SPEED_
#: MAX_SENTINEL_KMH` (1,000,000, `belief/ai_pilot_wheel.py`), a protocol
#: sentinel duplicated across the seam like every other cross-subproject
#: constant in this codebase (module independence) -- this bound exists
#: only to reject a wildly malformed value, not to police body-layer's
#: own choice of sentinel.
_AI_PILOT_GOAL_SPEED_MIN_KMH = 0.0
_AI_PILOT_GOAL_SPEED_MAX_KMH = 2_000_000.0
_AI_PILOT_GOAL_VALID_PARAMS: tuple[str, ...] = ("heading", "altitude", "speed")
_AI_PILOT_GOAL_VALID_ALTITUDE_REFS: tuple[str, ...] = ("radar", "barometric")
_AI_PILOT_GOAL_VALID_HVRT_DIRECTIONS: tuple[str, ...] = (
    "left",
    "right",
    "forward",
    "back",
)
#: `hvrt_step`'s own closed vocabulary -- the one-shot altitude-tap
#: trigger (see `CommandSender.send_ai_pilot_goal`'s docstring).
_AI_PILOT_GOAL_VALID_HVRT_STEPS: tuple[str, ...] = ("up", "down")

#: `cbtm_action`'s own closed vocabulary -- the one-shot align/break
#: channel, same sibling-field shape as `hvrt_step` above.
_AI_PILOT_GOAL_VALID_CBTM_ACTIONS: tuple[str, ...] = (
    "align",
    "align_for_launch",
    "break_left",
    "break_right",
    "break_away",
)

#: `/command/flight`'s own bounds -- shape validation only, same division
#: of labour as `/command/ai_pilot_goal`'s own clamps: `Export.lua`'s own
#: `flight_desired.handle_flight_command` checks every bound again and
#: refuses the whole request (an ack reason, not a dropped message) if any
#: one is violated, rather than trusting this layer's check alone.
_FLIGHT_SEQ_MAX = 2**31 - 1
#: Same ceiling as `_RESET_EPOCH_MAX` below: the epoch IS body-layer's
#: reset epoch (`ConsolePerceptionRunner.command_reset_epoch`, wall-clock
#: milliseconds, ~1.8e12), so a 2**31 bound would reject every real
#: message. Lua encodes it with `%.0f`, so 2**53 is safe end to end.
_FLIGHT_EPOCH_MAX = 2**53 - 1
_FLIGHT_VALID_KINDS: tuple[str, ...] = (
    "set",
    "take",
    "release",
    "align",
    "align_for_launch",
    "recover",
    "translate",
    "hover_hold",
    "hover_step",
)
_FLIGHT_CONTROL_VALID_ALT_REFS: tuple[str, ...] = ("agl", "baro")
_FLIGHT_VALID_TURN_STYLES: tuple[str, ...] = ("normal", "break", "break_away")
#: `limits` fields -- generous sanity bounds, same posture as every other
#: `/command/*` endpoint's own clamps (real cockpit/behaviour limits are
#: body-layer's `tuning.py` job, not this layer's).
_FLIGHT_CONTROL_LIMITS_BOUNDS: dict[str, tuple[float, float]] = {
    "takeover_level_bank_deg": (0.0, 90.0),
    "floor_agl_m": (0.0, 2000.0),
    "min_ias_kmh": (0.0, 500.0),
    "max_ias_kmh": (0.0, 500.0),
    "on_ground_agl_threshold_m": (0.0, 100.0),
    # `arm_lease_s` is itself a safety margin (the park-then-unpark escape
    # window), not a flight-behaviour knob, so it gets a tight ceiling of
    # its own rather than the generous sanity bound every other limit here
    # shares -- must match `Export.lua`'s own `FC_LIMIT_BOUNDS.arm_
    # lease_s` and body-layer's `tuning.py` `ARM_LEASE_S` `hi` exactly.
    "arm_lease_s": (0.0, 10.0),
    # Matched key-for-key with `Export.lua`'s own `FC_LIMIT_BOUNDS` -- a
    # field this dict does not name is silently dropped by the loop below,
    # never forwarded at all, so adding a wire key to body-layer's
    # `flight_control_limits()` without a matching entry here would be a
    # silent loss, not a rejection. Bank and climb rate have no number
    # limit: the limit comes from available power.
    "max_turn_bank_deg": (0.0, 60.0),
    "speed_band_frac": (0.0, 1.0),
    "alt_band_frac": (0.0, 1.0),
    "alt_band_min_m": (0.0, 100.0),
    "turn_rate_band_frac": (0.0, 1.0),
    "heading_band_deg": (0.0, 90.0),
    # Mode-1 batch additions (`Export.lua`'s own `FC_LIMIT_BOUNDS`,
    # same key-for-key matching requirement).
    "retreating_blade_stall_ias_kmh": (0.0, 500.0),
    "vrs_ias_threshold_kmh": (0.0, 200.0),
    "vrs_max_descent_mps": (0.0, 50.0),
    # The VRS cap's ceiling at 0 km/h, same key-for-key matching
    # requirement.
    "vrs_tight_max_descent_mps": (0.0, 50.0),
}
#: `/command/flight`'s own numeric fields -- same generous-sanity-bound
#: posture as `_FLIGHT_CONTROL_LIMITS_BOUNDS` above.
_FLIGHT_FIELD_BOUNDS: dict[str, tuple[float, float]] = {
    "heading_deg": (0.0, 360.0),
    "alt_m": (-500.0, 20_000.0),
    "ias_kmh": (0.0, 2_000_000.0),
    # The break's own signed rate override. Generous sanity bound (same
    # posture as every other field here); `rules/actions.py`'s own
    # `ActionParam(lo=1, hi=90)` is the tight, domain-specific bound on the
    # magnitude the rule can ever send.
    "turn_rate_deg_s": (-90.0, 90.0),
    # The hover part (BL-B144): a slide's speed, a move up or down's rate and
    # its stop; the rule's own numbers are tighter (`config/rules/flight.lua`).
    "hover_kmh": (0.0, 100.0),
    "hover_mps": (0.0, 10.0),
    "hover_stop_m": (0.0, 1_000.0),
}
#: The hover part's closed vocabularies (BL-B144).
_FLIGHT_VALID_HOVER: dict[str, tuple[str, ...]] = {
    "hover_h": ("left", "right", "forward", "back", "hold"),
    "hover_v": ("up", "down"),
}

#: `/command/reset`'s own bound -- shape validation only, same posture as
#: every other `/command/*` endpoint's own clamp. Body-layer mints `epoch`
#: from a wall-clock millisecond timestamp (`int(time.time() * 1000)`),
#: well under the JSON/JS safe-integer ceiling; a non-negative whole number
#: is all this layer needs to check -- `Export.lua`'s own
#: `handle_reset_command` does not interpret the value at all, only echoes
#: it back verbatim.
_RESET_EPOCH_MAX = 2**53 - 1


def _handle_telemetry_latest(cache: TelemetryCache) -> dict[str, Any] | None:
    sample = cache.latest()
    return None if sample is None else sample.to_dict()


def _handle_world_objects_latest(
    cache: WorldObjectsCache,
) -> dict[str, Any] | None:
    snapshot = cache.latest()
    return None if snapshot is None else snapshot.to_dict()


def _handle_unit_velocity_latest(
    cache: UnitVelocityCache,
) -> dict[str, Any] | None:
    record = cache.latest_with_receipt()
    if record is None:
        return None
    snapshot, received_monotonic_s = record
    payload = snapshot.to_dict()
    payload["observation_age_s"] = time.monotonic() - received_monotonic_s
    return payload


def _handle_line_of_sight_latest(
    cache: LineOfSightCache,
) -> dict[str, Any] | None:
    snapshot = cache.latest()
    return None if snapshot is None else snapshot.to_dict()


def _handle_mission_start_latest(
    cache: MissionStartCache,
) -> dict[str, Any] | None:
    event = cache.latest()
    return None if event is None else event.to_dict()


def _handle_flight_roster_latest(
    cache: MissionStartCache,
) -> dict[str, Any] | None:
    state = cache.latest_roster()
    return None if state is None else state.to_dict()


#: `GET /mission_start/miz` outcomes -- see `_handle_mission_start_miz`.
#: `status` is the HTTP status; `data`/`error` are mutually exclusive
#: (exactly one is non-`None`), mirroring `MissionFileResult`'s own
#: "key/data/error" shape.
@dataclass(frozen=True, slots=True)
class _MissionStartMizResponse:
    status: int
    data: bytes | None
    error: dict[str, Any] | None


def _handle_mission_start_miz(
    file_cache: MissionFileCache, requested_key: str | None
) -> _MissionStartMizResponse:
    """Serves the **cached temp-copy bytes** of the current mission-start
    event. `requested_key` is the `?key=` query parameter, required --
    `400` if absent/empty (a client that doesn't know the key has nothing
    useful to ask for).

    `404` if no mission file is currently cached (no event has fired
    yet, or the current event's file failed to read/validate --
    `MissionFileResult.error` is set). `409` if `requested_key` does not
    match the current event's key -- "a newer event has replaced the
    cache" (the race a plain prompt-time read cannot cover; the other
    half, reading the temp copy before it is overwritten, is
    `MissionStartReceiver`'s "read it promptly" at event-receipt time)."""
    if not requested_key:
        return _MissionStartMizResponse(
            400, None, {"error": "query parameter 'key' is required"}
        )
    result = file_cache.latest()
    if result is None or result.data is None or result.key is None:
        return _MissionStartMizResponse(404, None, {"error": "no mission file cached"})
    if result.key != requested_key:
        return _MissionStartMizResponse(
            409,
            None,
            {"error": "requested key does not match the current mission's key"},
        )
    return _MissionStartMizResponse(200, result.data, None)


def _handle_firing_latest(tracker: EmitterTracker) -> dict[str, Any]:
    """Never `null` -- see this endpoint's own docstring in the module
    docstring for why there is no "cache empty" state to distinguish from
    "nothing is firing"."""
    return tracker.snapshot()


def _handle_ptt_state(cache: PttCache, spu8_cache: Spu8Cache) -> dict[str, Any] | None:
    """`null` until the trigger first moves. That is the ordinary startup
    state, not an error -- `Export.lua` sends a line only on change, so an
    untouched trigger produces nothing. A consumer reads `null` as "not
    pressed", which is also what it means.

    **The served `"intercom"` field is gated by the SPU-8 switches**:
    `"intercom"` is `sample.intercom and spu8_gate_open`, where
    `spu8_gate_open` is `False` whenever `spu8_cache.latest() is None` --
    fail-safe-closed, an unknown intercom state must not let capture
    through.
    `"radio"` is untouched -- a full press is talking to ATC/another
    player, independent of the SPU-8 gate. This is the entire capture-
    gating mechanism: `audio-adapter`'s `DcsPTT` already reads `"intercom"`
    verbatim off the wire."""
    sample = cache.latest()
    if sample is None:
        return None
    spu8_sample = spu8_cache.latest()
    spu8_gate_open = spu8_sample is not None and spu8_sample.gate_open
    payload = sample.to_api_dict()
    payload["intercom"] = sample.intercom and spu8_gate_open
    return payload


def _handle_spu8_state(cache: Spu8Cache) -> dict[str, Any] | None:
    """`null` before the first SPU-8 line arrives -- same "not an error"
    posture as `/ptt/state`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_watched_args_latest(
    cache: WatchedArgsCache,
) -> dict[str, Any] | None:
    """`null` before the first watched-args line arrives -- same "not an
    error" posture as `/spu8/state`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _validate_arg_list(raw: Any) -> list[int] | None:
    """Shared shape validation for an `"args"` field, used by both
    `/command/watch_args` and `/query/read_args` -- a list of non-bool ints in
    `[0, MAX_WATCHED_ARG_NUMBER]`, deduped, at most `MAX_WATCHED_ARGS`
    entries. Returns the deduped, sorted list, or `None` if `raw` fails
    any of those checks (the caller responds `400`)."""
    if not isinstance(raw, list):
        return None
    seen: set[int] = set()
    for item in raw:
        if (
            isinstance(item, bool)
            or not isinstance(item, int)
            or not (0 <= item <= MAX_WATCHED_ARG_NUMBER)
        ):
            return None
        seen.add(item)
    if len(seen) > MAX_WATCHED_ARGS:
        return None
    return sorted(seen)


def _handle_sight_servo_latest(
    cache: SightServoCache,
) -> dict[str, Any] | None:
    """`null` before the first sight-servo line arrives -- same "not an
    error" posture as `/watched_args/latest`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_payload_latest(
    cache: PayloadCache,
) -> dict[str, Any] | None:
    """`null` before the first payload line arrives -- same "not an
    error" posture as `/sight_servo/latest`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_ai_pilot_wheel_latest(
    cache: AiPilotWheelCache,
) -> dict[str, Any] | None:
    """`null` before the first AI-pilot-wheel line arrives -- same "not an
    error" posture as `/sight_servo/latest`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_flight_control_latest(
    cache: FlightControlCache,
) -> dict[str, Any] | None:
    """`null` before the first flight-control line arrives -- same "not an
    error" posture as `/ai_pilot_wheel/latest`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_flight_desired_latest(
    cache: FlightDesiredCache,
) -> dict[str, Any] | None:
    """`null` before the first flight-desired line arrives -- same "not
    an error" posture as `/flight_control/latest`."""
    sample = cache.latest()
    return None if sample is None else sample.to_api_dict()


def _handle_petrovich_indication_latest(
    cache: PetrovichIndicationCache,
) -> dict[str, Any] | None:
    sample = cache.latest()
    return None if sample is None else sample.to_dict()


def _handle_petrovich_wheel_latest(
    cache: PetrovichWheelCache,
) -> dict[str, Any] | None:
    sample = cache.latest()
    return None if sample is None else sample.to_dict()


def _make_handler(
    cache: TelemetryCache,
    world_objects_cache: WorldObjectsCache,
    petrovich_indication_cache: PetrovichIndicationCache,
    petrovich_wheel_cache: PetrovichWheelCache,
    command_sender: CommandSender | None,
    audio_sender: AudioPlaybackSender | None,
    unit_velocity_cache: UnitVelocityCache,
    ptt_cache: PttCache,
    spu8_cache: Spu8Cache,
    line_of_sight_cache: LineOfSightCache,
    look_direction_sender: LookDirectionSender | None,
    emitter_tracker: EmitterTracker,
    mission_start_cache: MissionStartCache,
    mission_file_cache: MissionFileCache,
    watched_args_cache: WatchedArgsCache,
    sight_servo_cache: SightServoCache,
    arg_read_broker: ArgReadBroker | None,
    payload_cache: PayloadCache,
    ai_pilot_wheel_cache: AiPilotWheelCache,
    flight_control_cache: FlightControlCache,
    flight_desired_cache: FlightDesiredCache,
    debug_buffer: DebugBuffer | None = None,
    wingman_sender: WingmanSender | None = None,
    radio_cache: RadioCache | None = None,
    dcs_install: Path | None = None,
) -> type[BaseHTTPRequestHandler]:
    radio_state = radio_cache if radio_cache is not None else RadioCache()

    class TelemetryRequestHandler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            parsed = urlparse(self.path)
            path = parsed.path
            if debug_buffer is not None and path.startswith("/debug/"):
                self._respond_json(
                    *debug_routes.handle_get(path, parsed.query, debug_buffer)
                )
                return
            if path == _TELEMETRY_LATEST_PATH:
                self._respond_json(200, _handle_telemetry_latest(cache))
                return
            if path == _WORLD_OBJECTS_LATEST_PATH:
                self._respond_json(
                    200, _handle_world_objects_latest(world_objects_cache)
                )
                return
            if path == _UNIT_VELOCITY_LATEST_PATH:
                self._respond_json(
                    200, _handle_unit_velocity_latest(unit_velocity_cache)
                )
                return
            if path == _LINE_OF_SIGHT_LATEST_PATH:
                self._respond_json(
                    200, _handle_line_of_sight_latest(line_of_sight_cache)
                )
                return
            if path == _GATHER_LATEST_PATH:
                answer = line_of_sight_cache.latest_gather()
                self._respond_json(200, None if answer is None else answer.to_dict())
                return
            if path == _ROADS_LATEST_PATH:
                roads = line_of_sight_cache.latest_roads()
                self._respond_json(200, None if roads is None else roads.to_dict())
                return
            if path == _AIRBASES_LATEST_PATH:
                airbases = line_of_sight_cache.latest_airbases()
                self._respond_json(
                    200, None if airbases is None else airbases.to_dict()
                )
                return
            if path == _SCENERY_LATEST_PATH:
                scenery = line_of_sight_cache.latest_scenery()
                self._respond_json(200, None if scenery is None else scenery.to_dict())
                return
            if path.startswith(_DCS_FILES_PREFIX):
                self._handle_dcs_file(path[len(_DCS_FILES_PREFIX) :])
                return
            if path == _MISSION_START_LATEST_PATH:
                self._respond_json(
                    200, _handle_mission_start_latest(mission_start_cache)
                )
                return
            if path == _FLIGHT_ROSTER_LATEST_PATH:
                self._respond_json(
                    200, _handle_flight_roster_latest(mission_start_cache)
                )
                return
            if path == _MISSION_START_MIZ_PATH:
                requested_key = parse_qs(parsed.query).get("key", [None])[0]
                miz_response = _handle_mission_start_miz(
                    mission_file_cache, requested_key
                )
                if miz_response.error is not None:
                    self._respond_json(miz_response.status, miz_response.error)
                else:
                    assert miz_response.data is not None
                    self._respond_bytes(
                        miz_response.status, "application/zip", miz_response.data
                    )
                return
            if path == _FIRING_LATEST_PATH:
                firing = _handle_firing_latest(emitter_tracker)
                if emitter_tracker.firing_records.available():
                    firing["firing_records_available"] = True
                self._respond_json(200, firing)
                return
            if path == _FIRING_RECORDS_PATH:
                self._respond_json(200, emitter_tracker.firing_records.snapshot())
                return
            if path == _PTT_STATE_PATH:
                self._respond_json(200, _handle_ptt_state(ptt_cache, spu8_cache))
                return
            if path == "/radio/state":
                snapshot = radio_state.snapshot
                mission = mission_start_cache.latest()
                awaiting_mission = (
                    [mission.sequence, mission.received_wall_clock_s]
                    if snapshot.bootstrap_after is not None
                    and mission is not None
                    and mission.received_wall_clock_s >= snapshot.bootstrap_after
                    else None
                )
                self._respond_json(
                    200,
                    {**snapshot.state.to_dict(), "awaiting_mission": awaiting_mission},
                )
                return
            if path == _SPU8_STATE_PATH:
                self._respond_json(200, _handle_spu8_state(spu8_cache))
                return
            if path == _WATCHED_ARGS_LATEST_PATH:
                self._respond_json(200, _handle_watched_args_latest(watched_args_cache))
                return
            if path == _SIGHT_SERVO_LATEST_PATH:
                self._respond_json(200, _handle_sight_servo_latest(sight_servo_cache))
                return
            if path == _PAYLOAD_LATEST_PATH:
                self._respond_json(200, _handle_payload_latest(payload_cache))
                return
            if path == _AI_PILOT_WHEEL_LATEST_PATH:
                self._respond_json(
                    200, _handle_ai_pilot_wheel_latest(ai_pilot_wheel_cache)
                )
                return
            if path == _FLIGHT_CONTROL_LATEST_PATH:
                self._respond_json(
                    200, _handle_flight_control_latest(flight_control_cache)
                )
                return
            if path == _FLIGHT_DESIRED_LATEST_PATH:
                self._respond_json(
                    200, _handle_flight_desired_latest(flight_desired_cache)
                )
                return
            if path == _PETROVICH_INDICATION_LATEST_PATH:
                self._respond_json(
                    200,
                    _handle_petrovich_indication_latest(petrovich_indication_cache),
                )
                return
            if path == _PETROVICH_WHEEL_LATEST_PATH:
                self._respond_json(
                    200, _handle_petrovich_wheel_latest(petrovich_wheel_cache)
                )
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def do_POST(self) -> None:
            path = urlparse(self.path).path
            if path == _FIRING_RECORDS_PATH:
                self._handle_firing_acknowledgement()
                return
            if debug_buffer is not None and path.startswith("/debug/"):
                length = int(self.headers.get("Content-Length", "0") or "0")
                raw_body = self.rfile.read(length) if length > 0 else b""
                try:
                    data = json.loads(raw_body.decode("utf-8"))
                except (json.JSONDecodeError, UnicodeDecodeError):
                    self._respond_json(400, {"error": "body must be valid JSON"})
                    return
                self._respond_json(
                    *debug_routes.handle_post(path, data, command_sender)
                )
                return
            if path == _COMMAND_PETROVICH_SEARCH_PATH:
                self._handle_command_petrovich_search()
                return
            if path == _COMMAND_LOOK_DIRECTION_PATH:
                self._handle_command_look_direction()
                return
            if path == _COMMAND_PROBE_POINTS_PATH:
                self._handle_command_probe_points()
                return
            if path == _COMMAND_WINGMAN_SIGHTLINES_PATH:
                self._handle_command_wingman_sightlines()
                return
            if path == _COMMAND_TERRAIN_POINTS_PATH:
                self._handle_command_terrain_points()
                return
            if path == _COMMAND_GATHER_PATH:
                self._handle_command_gather()
                return
            if path == _COMMAND_SCENERY_PATH:
                self._handle_command_scenery()
                return
            if path == _COMMAND_ROADS_PATH:
                self._handle_command_gather(roads=True)
                return
            if path == _COMMAND_AIRBASES_PATH:
                self._handle_command_airbases()
                return
            if path == _AUDIO_PLAY_PATH:
                self._handle_audio_play()
                return
            if path == _AUDIO_STOP_PATH:
                self._handle_audio_stop()
                return
            if path == _COMMAND_COVER_ME_PATH:
                self._handle_command_cover_me()
                return
            if path == _COMMAND_COCKPIT_SWITCH_PATH:
                self._handle_command_cockpit_switch()
                return
            if path == _COMMAND_WATCH_ARGS_PATH:
                self._handle_command_watch_args()
                return
            if path == _QUERY_READ_ARGS_PATH:
                self._handle_query_read_args()
                return
            if path == _COMMAND_SIGHT_TARGET_PATH:
                self._handle_command_sight_target()
                return
            if path == _COMMAND_AI_PILOT_GOAL_PATH:
                self._handle_command_ai_pilot_goal()
                return
            if path == _COMMAND_FLIGHT_PATH:
                self._handle_command_flight()
                return
            if path == _COMMAND_FLIGHT_LEASE_PATH:
                self._handle_command_flight_lease()
                return
            if path == _COMMAND_RESET_PATH:
                self._handle_command_reset()
                return
            if path == _COMMAND_WINGMAN_PATH:
                self._handle_command_wingman()
                return
            if path == _COMMAND_MESSAGE_PATH:
                self._handle_command_message()
                return
            self._respond_json(404, {"error": f"not found: {path}"})

        def _handle_command_wingman(self) -> None:
            if wingman_sender is None:
                self._respond_json(503, {"error": "wingman channel not configured"})
                return
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            try:
                command = parse_wingman_command(data)
            except WingmanCommandError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                wingman_sender.send_wingman(command)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_message(self) -> None:
            if wingman_sender is None:
                self._respond_json(503, {"error": "wingman channel not configured"})
                return
            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            try:
                text = parse_screen_message(data)
            except ScreenMessageError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                wingman_sender.send_message(text)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_petrovich_search(self) -> None:
            if command_sender is None:
                self._respond_json(503, {"error": "command channel not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            mode = data.get("mode")
            if mode not in _VALID_SEARCH_MODES:
                self._respond_json(
                    400,
                    {
                        "error": (
                            f"'mode' must be one of {_VALID_SEARCH_MODES}, got {mode!r}"
                        )
                    },
                )
                return

            try:
                command_sender.send_command(mode)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_look_direction(self) -> None:
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            hour = data.get("hour")
            if (
                isinstance(hour, bool)
                or not isinstance(hour, int)
                or not (_LOOK_DIRECTION_HOUR_MIN <= hour <= _LOOK_DIRECTION_HOUR_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'hour' must be an integer in "
                            f"[{_LOOK_DIRECTION_HOUR_MIN}, "
                            f"{_LOOK_DIRECTION_HOUR_MAX}], got {hour!r}"
                        )
                    },
                )
                return

            fov_half_deg = data.get("fov_half_deg")
            if (
                isinstance(fov_half_deg, bool)
                or not isinstance(fov_half_deg, int)
                or not (
                    _LOOK_DIRECTION_FOV_MIN_DEG
                    <= fov_half_deg
                    <= _LOOK_DIRECTION_FOV_MAX_DEG
                )
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'fov_half_deg' must be an integer in "
                            f"[{_LOOK_DIRECTION_FOV_MIN_DEG}, "
                            f"{_LOOK_DIRECTION_FOV_MAX_DEG}], got {fov_half_deg!r}"
                        )
                    },
                )
                return

            try:
                look_direction_sender.send_look_direction(hour, fov_half_deg)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_probe_points(self) -> None:
            """`POST /command/probe_points` -- forwards to the same
            `LookDirectionSender` instance `/command/look_direction`
            uses (one Hook listener, several ops). `{"seq": int, "points": [[x, z],
            ...]}`; at most `MAX_PROBE_POINTS` points, each an integer
            pair with `|x|, |z| <= _PROBE_POINTS_COORD_ABS_MAX`. An empty
            `points` list is valid -- it is how a caller clears an open
            check's probes."""
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            seq = data.get("seq")
            if (
                isinstance(seq, bool)
                or not isinstance(seq, int)
                or not (0 <= seq <= _PROBE_POINTS_SEQ_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            f"'seq' must be an integer in [0, {_PROBE_POINTS_SEQ_MAX}], "
                            f"got {seq!r}"
                        )
                    },
                )
                return

            points_raw = data.get("points")
            if not isinstance(points_raw, list) or len(points_raw) > (
                _PROBE_POINTS_MAX_POINTS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'points' must be a list of at most "
                            f"{_PROBE_POINTS_MAX_POINTS} [x, z] pairs, got {points_raw!r}"
                        )
                    },
                )
                return

            points: list[tuple[int, int]] = []
            for point in points_raw:
                if (
                    not isinstance(point, list)
                    or len(point) != 2
                    or any(isinstance(coord, bool) for coord in point)
                    or not all(isinstance(coord, int) for coord in point)
                    or not all(
                        -_PROBE_POINTS_COORD_ABS_MAX
                        <= coord
                        <= _PROBE_POINTS_COORD_ABS_MAX
                        for coord in point
                    )
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "each point must be an [x, z] integer pair with "
                                f"|x|, |z| <= {_PROBE_POINTS_COORD_ABS_MAX}, got "
                                f"{point!r}"
                            )
                        },
                    )
                    return
                points.append((point[0], point[1]))

            try:
                look_direction_sender.send_probe_points(seq, points)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_wingman_sightlines(self) -> None:
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    raise ValueError("invalid body length")
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except (ValueError, RecursionError):
                self._respond_json(400, {"error": "expected bounded JSON body"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "expected JSON object"})
                return
            request_id = data.get("request_id")
            rays = data.get("rays")
            if (
                type(request_id) is not int
                or not 0 < request_id <= WINGMAN_RAY_MAX_ID
                or not isinstance(rays, list)
                or not 1 <= len(rays) <= MAX_WINGMAN_RAYS
                or any(
                    not isinstance(ray, list)
                    or len(ray) != 6
                    or any(
                        type(coord) not in (int, float)
                        or not -WINGMAN_RAY_COORD_MAX <= coord <= WINGMAN_RAY_COORD_MAX
                        for coord in ray
                    )
                    for ray in rays
                )
            ):
                self._respond_json(400, {"error": "invalid sightline batch"})
                return
            try:
                look_direction_sender.send_wingman_sightlines(request_id, rays)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_gather(self, roads: bool = False) -> None:
            """`POST /command/gather` -- validated by `schema.gather`,
            relayed to the LOS Hook listener (WM-M12). With `roads`,
            `POST /command/roads`: the same runs, relayed as the `roads` op
            (WM-M15)."""
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = -1
            if not 0 <= length <= _GATHER_MAX_BODY_BYTES:
                self._respond_json(400, {"error": "bad Content-Length"})
                return
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
                seq, runs = validate_gather_request(data)
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            except GatherRequestError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                if roads:
                    look_direction_sender.send_roads(seq, runs)
                else:
                    look_direction_sender.send_gather(seq, runs)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_airbases(self) -> None:
            """`POST /command/airbases` -- `{"seq"}`, relayed to the LOS Hook
            listener (WM-M15)."""
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = -1
            if not 0 <= length <= _AIRBASES_MAX_BODY_BYTES:
                self._respond_json(400, {"error": "bad Content-Length"})
                return
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                seq = validate_airbases_request(json.loads(raw_body.decode("utf-8")))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            except AirbasesRequestError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                look_direction_sender.send_airbases(seq)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_scenery(self) -> None:
            """`POST /command/scenery` -- validated by `schema.scenery`,
            relayed to the LOS Hook listener (WM-M14)."""
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return
            try:
                length = int(self.headers.get("Content-Length", "0") or "0")
            except ValueError:
                length = -1
            if not 0 <= length <= _SCENERY_MAX_BODY_BYTES:
                self._respond_json(400, {"error": "bad Content-Length"})
                return
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                request = validate_scenery_request(json.loads(raw_body.decode("utf-8")))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            except SceneryRequestError as exc:
                self._respond_json(400, {"error": str(exc)})
                return
            try:
                look_direction_sender.send_scenery(request)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_dcs_file(self, rest: str) -> None:
            """`GET /dcs_files/` (installed terrains) and
            `GET /dcs_files/<theatre>/<name>` with an `ETag`, `304` when
            `If-None-Match` names it -- see `collector.dcs_files`."""
            if dcs_install is None:
                self._respond_json(503, {"error": "DCS install not configured"})
                return
            if rest == "":
                self._respond_json(200, {"terrains": list_terrains(dcs_install)})
                return
            theatre, sep, name = rest.partition("/")
            if not sep:
                self._respond_json(404, {"error": "not found"})
                return
            try:
                etag = terrain_file_etag(dcs_install, theatre, name)
                if self.headers.get("If-None-Match") == etag:
                    self.send_response(304)
                    self.send_header("ETag", etag)
                    self.end_headers()
                    return
                body = read_terrain_file(dcs_install, theatre, name)
            except DcsFileUnavailable as exc:
                self._respond_json(404, {"error": str(exc)})
                return
            self._respond_bytes(
                200,
                "text/plain; charset=utf-8",
                body,
                {"ETag": etag},
            )

        def _handle_command_terrain_points(self) -> None:
            """`POST /command/terrain_points` -- a sibling op of
            `probe_points`: forwards to the same
            `LookDirectionSender` instance. `{"seq": int, "points":
            [[x, z], ...]}`; at most `MAX_TERRAIN_POINTS` points, each
            an integer pair with `|x|, |z| <= _TERRAIN_POINTS_COORD_
            ABS_MAX`. An empty `points` list is valid."""
            if look_direction_sender is None:
                self._respond_json(503, {"error": "look direction not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            seq = data.get("seq")
            if (
                isinstance(seq, bool)
                or not isinstance(seq, int)
                or not (0 <= seq <= _TERRAIN_POINTS_SEQ_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            f"'seq' must be an integer in [0, {_TERRAIN_POINTS_SEQ_MAX}], "
                            f"got {seq!r}"
                        )
                    },
                )
                return

            points_raw = data.get("points")
            if not isinstance(points_raw, list) or len(points_raw) > (
                _TERRAIN_POINTS_MAX_POINTS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'points' must be a list of at most "
                            f"{_TERRAIN_POINTS_MAX_POINTS} [x, z] pairs, got "
                            f"{points_raw!r}"
                        )
                    },
                )
                return

            points: list[tuple[int, int]] = []
            for point in points_raw:
                if (
                    not isinstance(point, list)
                    or len(point) != 2
                    or any(isinstance(coord, bool) for coord in point)
                    or not all(isinstance(coord, int) for coord in point)
                    or not all(
                        -_TERRAIN_POINTS_COORD_ABS_MAX
                        <= coord
                        <= _TERRAIN_POINTS_COORD_ABS_MAX
                        for coord in point
                    )
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "each point must be an [x, z] integer pair with "
                                f"|x|, |z| <= {_TERRAIN_POINTS_COORD_ABS_MAX}, got "
                                f"{point!r}"
                            )
                        },
                    )
                    return
                points.append((point[0], point[1]))

            try:
                look_direction_sender.send_terrain_points(seq, points)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_cover_me(self) -> None:
            if command_sender is None:
                self._respond_json(503, {"error": "command channel not configured"})
                return

            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 2 <= length <= 64:
                    raise ValueError("invalid length for an empty JSON object")
                data = json.loads(self.rfile.read(length).decode("utf-8"))
            except ValueError:
                self._respond_json(400, {"error": "body must be an empty JSON object"})
                return
            if data != {}:
                self._respond_json(400, {"error": "body must be an empty JSON object"})
                return

            try:
                command_sender.send_cover_me()
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_cockpit_switch(self) -> None:
            """`POST /command/cockpit_switch` -- shape validation only
            (device/cmd integers, value finite), **no allow-list of which
            (device, cmd) pairs are accepted** (user direction, see
            `aircraft-layer/CLAUDE.md`'s "What this is" section). Reuses `command_sender` -- the same `CommandSender`
            instance `/command/petrovich_search` already forwards
            through, since both target `Export.lua`'s one inbound command
            listener."""
            if command_sender is None:
                self._respond_json(
                    503, {"error": "cockpit switch channel not configured"}
                )
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            device = data.get("device")
            if isinstance(device, bool) or not isinstance(device, int):
                self._respond_json(
                    400, {"error": f"'device' must be an integer, got {device!r}"}
                )
                return

            cmd = data.get("cmd")
            if isinstance(cmd, bool) or not isinstance(cmd, int):
                self._respond_json(
                    400, {"error": f"'cmd' must be an integer, got {cmd!r}"}
                )
                return

            value = data.get("value")
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                self._respond_json(
                    400,
                    {"error": f"'value' must be a finite number, got {value!r}"},
                )
                return

            try:
                command_sender.send_cockpit_switch(device, cmd, float(value))
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_watch_args(self) -> None:
            """`POST /command/watch_args` -- shape validation only
            (`watch_id` pattern, `args` list bounds -- see the module
            docstring's own entry for this endpoint). Reuses
            `command_sender`, the same `CommandSender` instance every
            other `Export.lua`-targeted write already forwards through."""
            if command_sender is None:
                self._respond_json(503, {"error": "watch_args channel not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            watch_id = data.get("watch_id")
            if not isinstance(watch_id, str) or not _WATCH_ID_RE.fullmatch(watch_id):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'watch_id' must be a 1-16 char [A-Za-z0-9_] "
                            f"string, got {watch_id!r}"
                        )
                    },
                )
                return

            args = _validate_arg_list(data.get("args"))
            if args is None:
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'args' must be a list of at most "
                            f"{MAX_WATCHED_ARGS} integers in "
                            f"[0, {MAX_WATCHED_ARG_NUMBER}]"
                        )
                    },
                )
                return

            try:
                command_sender.send_watch_args(watch_id, args)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_query_read_args(self) -> None:
            """`POST /query/read_args` -- the one *synchronous* write path
            on this API.
            Shape validation only (same `args` bounds as `/command/
            watch_args`), then blocks this handler thread inside
            `ArgReadBroker.read` until Export.lua answers or the broker's
            own timeout elapses -- see the module docstring's own entry
            for this endpoint."""
            if arg_read_broker is None:
                self._respond_json(503, {"error": "read_args channel not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            args = _validate_arg_list(data.get("args"))
            if args is None:
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'args' must be a list of at most "
                            f"{MAX_WATCHED_ARGS} integers in "
                            f"[0, {MAX_WATCHED_ARG_NUMBER}]"
                        )
                    },
                )
                return

            try:
                result = arg_read_broker.read(args)
            except ArgReadBrokerBusy as exc:
                self._respond_json(503, {"error": str(exc)})
                return
            except ArgReadTimeout as exc:
                self._respond_json(504, {"error": str(exc)})
                return
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(
                200,
                {
                    "t": result.dcs_model_time_s,
                    "values": {str(arg): value for arg, value in result.values.items()},
                },
            )

        def _handle_command_sight_target(self) -> None:
            """`POST /command/sight_target` -- shape validation only
            (every field finite, each clamped to its own generous bound
            -- see the module docstring's own entry for this endpoint,
            including `t_sim`'s own bound). Reuses `command_sender`, the same
            `CommandSender` instance `/command/cockpit_switch` already
            forwards through, since both target `Export.lua`'s one
            inbound command listener."""
            if command_sender is None:
                self._respond_json(
                    503, {"error": "sight target channel not configured"}
                )
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            def _bounded_field(field: str, bound: float) -> float | None:
                value = data.get(field)
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or abs(value) > bound
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"{field!r} must be a finite number in "
                                f"[-{bound}, {bound}], got {value!r}"
                            )
                        },
                    )
                    return None
                return float(value)

            goal_az_deg = _bounded_field("goal_az_deg", _SIGHT_TARGET_AZ_BOUND)
            if goal_az_deg is None:
                return
            goal_el_deg = _bounded_field("goal_el_deg", _SIGHT_TARGET_EL_BOUND)
            if goal_el_deg is None:
                return
            goal_rate_az_deg_s = _bounded_field(
                "goal_rate_az_deg_s", _SIGHT_TARGET_RATE_BOUND
            )
            if goal_rate_az_deg_s is None:
                return
            goal_rate_el_deg_s = _bounded_field(
                "goal_rate_el_deg_s", _SIGHT_TARGET_RATE_BOUND
            )
            if goal_rate_el_deg_s is None:
                return
            # `t_sim` has no sign (DCS model time is never negative) --
            # bounded to `[0, _SIGHT_TARGET_TSIM_BOUND]`, not `+-`.
            t_sim_raw = data.get("t_sim")
            if (
                isinstance(t_sim_raw, bool)
                or not isinstance(t_sim_raw, (int, float))
                or not math.isfinite(t_sim_raw)
                or t_sim_raw < 0
                or t_sim_raw > _SIGHT_TARGET_TSIM_BOUND
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'t_sim' must be a finite number in "
                            f"[0, {_SIGHT_TARGET_TSIM_BOUND}], got {t_sim_raw!r}"
                        )
                    },
                )
                return
            t_sim = float(t_sim_raw)

            try:
                command_sender.send_sight_target(
                    goal_az_deg,
                    goal_el_deg,
                    goal_rate_az_deg_s,
                    goal_rate_el_deg_s,
                    t_sim,
                )
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_ai_pilot_goal(self) -> None:
            """`POST /command/ai_pilot_goal` -- mode 2's goal
            channel. Shape validation
            only, mirroring `/command/sight_target`'s own division of
            labour: every field finite/in-range where present, `param`/
            `altitude_target_ref`/`hvrt_direction` checked against their
            own closed vocabularies, `null` accepted for every optional
            field (the "only the fields matching `param` are meaningful"
            selector design). Reuses `command_sender`, the same instance
            every other `/command/*` endpoint on this listener forwards
            through."""
            if command_sender is None:
                self._respond_json(
                    503, {"error": "ai_pilot_goal channel not configured"}
                )
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            goal_seq_raw = data.get("goal_seq")
            if (
                isinstance(goal_seq_raw, bool)
                or not isinstance(goal_seq_raw, int)
                or not (0 <= goal_seq_raw <= _AI_PILOT_GOAL_SEQ_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'goal_seq' must be a whole number in "
                            f"[0, {_AI_PILOT_GOAL_SEQ_MAX}], got {goal_seq_raw!r}"
                        )
                    },
                )
                return

            param = data.get("param")
            if param is not None and param not in _AI_PILOT_GOAL_VALID_PARAMS:
                self._respond_json(
                    400,
                    {
                        "error": (
                            f"'param' must be one of {_AI_PILOT_GOAL_VALID_PARAMS} "
                            f"or null, got {param!r}"
                        )
                    },
                )
                return

            def _optional_bounded_field(
                field: str, lo: float, hi: float
            ) -> tuple[float | None, bool]:
                """`(value, ok)` -- `ok=False` means a 400 was already
                sent and the caller must return immediately. `None` is a
                legal value (the field was simply not supplied this
                message)."""
                value = data.get(field)
                if value is None:
                    return None, True
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < lo
                    or value > hi
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"{field!r} must be a finite number in "
                                f"[{lo}, {hi}] or null, got {value!r}"
                            )
                        },
                    )
                    return None, False
                return float(value), True

            heading_target_deg, ok = _optional_bounded_field(
                "heading_target_deg",
                _AI_PILOT_GOAL_HEADING_MIN_DEG,
                _AI_PILOT_GOAL_HEADING_MAX_DEG,
            )
            if not ok:
                return
            altitude_target_m, ok = _optional_bounded_field(
                "altitude_target_m",
                _AI_PILOT_GOAL_ALTITUDE_MIN_M,
                _AI_PILOT_GOAL_ALTITUDE_MAX_M,
            )
            if not ok:
                return
            speed_target_kmh, ok = _optional_bounded_field(
                "speed_target_kmh",
                _AI_PILOT_GOAL_SPEED_MIN_KMH,
                _AI_PILOT_GOAL_SPEED_MAX_KMH,
            )
            if not ok:
                return

            altitude_target_ref = data.get("altitude_target_ref")
            if (
                altitude_target_ref is not None
                and altitude_target_ref not in _AI_PILOT_GOAL_VALID_ALTITUDE_REFS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'altitude_target_ref' must be one of "
                            f"{_AI_PILOT_GOAL_VALID_ALTITUDE_REFS} or null, got "
                            f"{altitude_target_ref!r}"
                        )
                    },
                )
                return

            hvrt_direction = data.get("hvrt_direction")
            if (
                hvrt_direction is not None
                and hvrt_direction not in _AI_PILOT_GOAL_VALID_HVRT_DIRECTIONS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'hvrt_direction' must be one of "
                            f"{_AI_PILOT_GOAL_VALID_HVRT_DIRECTIONS} or null, got "
                            f"{hvrt_direction!r}"
                        )
                    },
                )
                return

            hvrt_step = data.get("hvrt_step")
            if (
                hvrt_step is not None
                and hvrt_step not in _AI_PILOT_GOAL_VALID_HVRT_STEPS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'hvrt_step' must be one of "
                            f"{_AI_PILOT_GOAL_VALID_HVRT_STEPS} or null, got "
                            f"{hvrt_step!r}"
                        )
                    },
                )
                return

            cbtm_action = data.get("cbtm_action")
            if (
                cbtm_action is not None
                and cbtm_action not in _AI_PILOT_GOAL_VALID_CBTM_ACTIONS
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'cbtm_action' must be one of "
                            f"{_AI_PILOT_GOAL_VALID_CBTM_ACTIONS} or null, got "
                            f"{cbtm_action!r}"
                        )
                    },
                )
                return

            cbtm_seq_raw = data.get("cbtm_seq")
            cbtm_seq: int | None
            if cbtm_seq_raw is None:
                cbtm_seq = None
            elif (
                isinstance(cbtm_seq_raw, bool)
                or not isinstance(cbtm_seq_raw, int)
                or not (0 <= cbtm_seq_raw <= _AI_PILOT_GOAL_SEQ_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'cbtm_seq' must be a whole number in "
                            f"[0, {_AI_PILOT_GOAL_SEQ_MAX}] or null, got "
                            f"{cbtm_seq_raw!r}"
                        )
                    },
                )
                return
            else:
                cbtm_seq = cbtm_seq_raw

            # The recovery-only wake flag. Optional, defaults `False`
            # (no-op when already there); a strict bool, same posture
            # every other closed-vocabulary field on this endpoint takes.
            wake_raw = data.get("wake", False)
            if not isinstance(wake_raw, bool):
                self._respond_json(
                    400,
                    {"error": f"'wake' must be a boolean, got {wake_raw!r}"},
                )
                return

            try:
                command_sender.send_ai_pilot_goal(
                    goal_seq_raw,
                    param,
                    heading_target_deg,
                    altitude_target_m,
                    altitude_target_ref,
                    speed_target_kmh,
                    hvrt_direction,
                    hvrt_step,
                    cbtm_action,
                    cbtm_seq,
                    wake_raw,
                )
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_flight(self) -> None:
            """`POST /command/flight` -- the one numbered flight
            channel. Shape
            validation only, mirroring `/command/ai_pilot_goal`'s own
            division of labour: `epoch`/`seq`/`until`/`kind` required,
            every other field optional and checked individually (every
            present field finite and in its own generous sanity bound; a
            field the message omits is `null` on the wire, "keep yours"
            to `Export.lua`, never rejected here). `turn` is a closed
            three-way int, `turn_style`/`alt_ref`/`hover_h`/`hover_v`
            closed vocabularies.
            Fields are flat on the body (never nested under a `"goal"`
            key) -- `Export.lua`'s own extraction helpers are nesting-
            blind, so there is no reason to nest them here either."""
            if command_sender is None:
                self._respond_json(503, {"error": "flight channel not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            epoch_raw = data.get("epoch")
            if (
                isinstance(epoch_raw, bool)
                or not isinstance(epoch_raw, int)
                or not (0 <= epoch_raw <= _FLIGHT_EPOCH_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'epoch' must be a whole number in "
                            f"[0, {_FLIGHT_EPOCH_MAX}], got {epoch_raw!r}"
                        )
                    },
                )
                return

            seq_raw = data.get("seq")
            if (
                isinstance(seq_raw, bool)
                or not isinstance(seq_raw, int)
                or not (0 <= seq_raw <= _FLIGHT_SEQ_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'seq' must be a whole number in "
                            f"[0, {_FLIGHT_SEQ_MAX}], got {seq_raw!r}"
                        )
                    },
                )
                return

            until_raw = data.get("until")
            if (
                isinstance(until_raw, bool)
                or not isinstance(until_raw, (int, float))
                or not math.isfinite(until_raw)
            ):
                self._respond_json(
                    400,
                    {"error": f"'until' must be a finite number, got {until_raw!r}"},
                )
                return

            kind = data.get("kind")
            if kind not in _FLIGHT_VALID_KINDS:
                self._respond_json(
                    400,
                    {
                        "error": (
                            f"'kind' must be one of {_FLIGHT_VALID_KINDS}, got {kind!r}"
                        )
                    },
                )
                return

            fields: dict[str, object] = {}
            for field, (lo, hi) in _FLIGHT_FIELD_BOUNDS.items():
                if field not in data or data[field] is None:
                    continue
                value = data[field]
                if (
                    isinstance(value, bool)
                    or not isinstance(value, (int, float))
                    or not math.isfinite(value)
                    or value < lo
                    or value > hi
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"'{field}' must be a finite number in "
                                f"[{lo}, {hi}], got {value!r}"
                            )
                        },
                    )
                    return
                fields[field] = float(value)
            if "turn" in data and data["turn"] is not None:
                turn_value = data["turn"]
                if (
                    isinstance(turn_value, bool)
                    or not isinstance(turn_value, int)
                    or turn_value not in (-1, 0, 1)
                ):
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "'turn' must be one of -1, 0, 1 or null, "
                                f"got {turn_value!r}"
                            )
                        },
                    )
                    return
                fields["turn"] = turn_value
            if "turn_style" in data and data["turn_style"] is not None:
                turn_style_value = data["turn_style"]
                if turn_style_value not in _FLIGHT_VALID_TURN_STYLES:
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "'turn_style' must be one of "
                                f"{_FLIGHT_VALID_TURN_STYLES} or null, got "
                                f"{turn_style_value!r}"
                            )
                        },
                    )
                    return
                fields["turn_style"] = turn_style_value
            if "alt_ref" in data and data["alt_ref"] is not None:
                alt_ref_value = data["alt_ref"]
                if alt_ref_value not in _FLIGHT_CONTROL_VALID_ALT_REFS:
                    self._respond_json(
                        400,
                        {
                            "error": (
                                "'alt_ref' must be one of "
                                f"{_FLIGHT_CONTROL_VALID_ALT_REFS} or null, got "
                                f"{alt_ref_value!r}"
                            )
                        },
                    )
                    return
                fields["alt_ref"] = alt_ref_value
            for field, allowed in _FLIGHT_VALID_HOVER.items():
                if field not in data or data[field] is None:
                    continue
                if data[field] not in allowed:
                    self._respond_json(
                        400,
                        {
                            "error": (
                                f"'{field}' must be one of {allowed} or null, "
                                f"got {data[field]!r}"
                            )
                        },
                    )
                    return
                fields[field] = data[field]

            try:
                command_sender.send_flight(
                    epoch_raw, seq_raw, float(until_raw), kind, fields
                )
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_flight_lease(self) -> None:
            """`POST /command/flight_lease` -- the unnumbered lease. Shape
            validation only: `epoch` a non-negative whole number (same
            bound as `/command/reset`), `limits` an optional object whose
            fields are each checked individually against
            `_FLIGHT_CONTROL_LIMITS_BOUNDS`."""
            if command_sender is None:
                self._respond_json(
                    503, {"error": "flight_lease channel not configured"}
                )
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            epoch_raw = data.get("epoch")
            if (
                isinstance(epoch_raw, bool)
                or not isinstance(epoch_raw, int)
                or not (0 <= epoch_raw <= _RESET_EPOCH_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'epoch' must be a whole number in "
                            f"[0, {_RESET_EPOCH_MAX}], got {epoch_raw!r}"
                        )
                    },
                )
                return

            limits_raw = data.get("limits")
            if limits_raw is not None and not isinstance(limits_raw, dict):
                self._respond_json(
                    400,
                    {
                        "error": f"'limits' must be an object or null, got {limits_raw!r}"
                    },
                )
                return
            limits: dict[str, float] = {}
            if limits_raw is not None:
                for field, (lo, hi) in _FLIGHT_CONTROL_LIMITS_BOUNDS.items():
                    if field not in limits_raw:
                        continue
                    value = limits_raw[field]
                    if (
                        isinstance(value, bool)
                        or not isinstance(value, (int, float))
                        or not math.isfinite(value)
                        or value < lo
                        or value > hi
                    ):
                        self._respond_json(
                            400,
                            {
                                "error": (
                                    f"limits.{field} must be a finite number in "
                                    f"[{lo}, {hi}], got {value!r}"
                                )
                            },
                        )
                        return
                    limits[field] = float(value)

            # The relayed terrain grid, validated on its own: a bad
            # terrain drops terrain only, never the lease or its limits
            # (the whole-message-reject-on-bad-field posture above is
            # deliberately NOT extended to this field). An absent or
            # malformed `terrain` simply sends no terrain this poll -- the
            # law's own `terrain_max_age_s` degrades a missing grid to
            # "floor beneath only".
            terrain_raw = data.get("terrain")
            terrain: str | None = None
            if isinstance(terrain_raw, str):
                if terrain_raw == "":
                    terrain = ""
                elif (
                    len(terrain_raw) <= _TERRAIN_RELAY_MAX_LEN
                    and _TERRAIN_RELAY_PATTERN.match(terrain_raw)
                    and _terrain_relay_passes_bounds(terrain_raw)
                ):
                    terrain = terrain_raw

            try:
                command_sender.send_flight_lease(
                    epoch_raw, limits if limits_raw is not None else None, terrain
                )
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_command_reset(self) -> None:
            """`POST /command/reset` -- body-layer's own process-start
            reset. Shape validation only:
            `epoch` a non-negative whole number, same division of
            labour as every other `/command/*` endpoint -- `Export.
            lua`'s own `handle_reset_command` does not interpret the
            value, only dispatches and echoes it back."""
            if command_sender is None:
                self._respond_json(503, {"error": "reset channel not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            epoch_raw = data.get("epoch")
            if (
                isinstance(epoch_raw, bool)
                or not isinstance(epoch_raw, int)
                or not (0 <= epoch_raw <= _RESET_EPOCH_MAX)
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'epoch' must be a whole number in "
                            f"[0, {_RESET_EPOCH_MAX}], got {epoch_raw!r}"
                        )
                    },
                )
                return

            try:
                command_sender.send_reset(epoch_raw)
            except CommandSendError as exc:
                self._respond_json(500, {"error": str(exc)})
                return
            self._respond_json(200, {"ok": True})

        def _handle_audio_play(self) -> None:
            if audio_sender is None:
                self._respond_json(503, {"error": "audio playback not configured"})
                return

            length = int(self.headers.get("Content-Length", "0") or "0")
            raw_body = self.rfile.read(length) if length > 0 else b""
            try:
                data = json.loads(raw_body.decode("utf-8"))
            except (json.JSONDecodeError, UnicodeDecodeError):
                self._respond_json(400, {"error": "body must be valid JSON"})
                return
            if not isinstance(data, dict):
                self._respond_json(400, {"error": "body must be a JSON object"})
                return

            audio_b64 = data.get("audio_b64")
            if not isinstance(audio_b64, str) or not audio_b64:
                self._respond_json(
                    400, {"error": "'audio_b64' must be a non-empty string"}
                )
                return
            try:
                audio = base64.b64decode(audio_b64, validate=True)
            except (binascii.Error, ValueError) as exc:
                self._respond_json(
                    400, {"error": f"'audio_b64' is not valid base64: {exc}"}
                )
                return
            if not audio:
                self._respond_json(400, {"error": "'audio_b64' decoded to no bytes"})
                return

            urgent = data.get("urgent", False)
            if not isinstance(urgent, bool):
                self._respond_json(400, {"error": "'urgent' must be a boolean"})
                return

            correlation_id = data.get("correlation_id")
            if correlation_id is not None and (
                not isinstance(correlation_id, str)
                or len(correlation_id) > _MAX_CORRELATION_ID_LEN
            ):
                self._respond_json(
                    400,
                    {
                        "error": (
                            "'correlation_id' must be a string of at most "
                            f"{_MAX_CORRELATION_ID_LEN} characters"
                        )
                    },
                )
                return

            # Never raises -- see AudioPlaybackSender.play_audio's own
            # docstring (never-raises posture, not
            # /command/petrovich_search's propagate-500 one).
            frequency_hz = data.get("frequency_hz")
            if frequency_hz is not None and (
                type(frequency_hz) is not int or frequency_hz <= 0
            ):
                self._respond_json(
                    400, {"error": "'frequency_hz' must be a positive integer"}
                )
                return
            if frequency_hz is None:
                audio_sender.play_audio(audio, urgent, correlation_id)
            else:
                audio_sender.play_audio(
                    audio, urgent, correlation_id, frequency_hz=frequency_hz
                )
            self._respond_json(200, {"ok": True})

        def _handle_audio_stop(self) -> None:
            """No request body is read -- `AudioPlaybackSender.interrupt`
            takes no arguments, so there is nothing to validate here
            (unlike every other `POST` handler above). Never raises --
            see `AudioPlaybackSender.interrupt`'s own docstring."""
            if audio_sender is None:
                self._respond_json(503, {"error": "audio playback not configured"})
                return
            audio_sender.interrupt()
            self._respond_json(200, {"ok": True})

        def _handle_firing_acknowledgement(self) -> None:
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= FIRING_RECORDS_PAGE_SIZE * 36 + 32:
                    raise ValueError("invalid body length")
                body = json.loads(self.rfile.read(size))
                tokens = body.get("ack") if isinstance(body, dict) else None
                if (
                    not isinstance(tokens, list)
                    or len(tokens) > FIRING_RECORDS_PAGE_SIZE
                    or any(
                        not isinstance(token, str)
                        or len(token) != 32
                        or any(c not in "0123456789abcdef" for c in token)
                        for token in tokens
                    )
                ):
                    raise ValueError("invalid acknowledgement")
            except (ValueError, RecursionError):
                self._respond_json(400, {"error": "invalid firing acknowledgement"})
                return
            emitter_tracker.firing_records.acknowledge(tokens)
            self._respond_json(200, {"ok": True})

        def _respond_json(self, status: int, body: Any) -> None:
            payload = json.dumps(body).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _respond_bytes(
            self,
            status: int,
            content_type: str,
            body: bytes,
            headers: dict[str, str] | None = None,
        ) -> None:
            """Raw bytes rather than JSON (`_respond_json` above):
            `GET /mission_start/miz` and `GET /dcs_files/...`."""
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            for key, value in (headers or {}).items():
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            logger.debug("%s - %s", self.address_string(), format % args)

    return TelemetryRequestHandler


class TelemetryAPIServer:
    """Owns the LAN-facing HTTP server; mirrors `CollectorServer`'s shape."""

    def __init__(
        self,
        cache: TelemetryCache,
        world_objects_cache: WorldObjectsCache | None = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        petrovich_indication_cache: PetrovichIndicationCache | None = None,
        petrovich_wheel_cache: PetrovichWheelCache | None = None,
        command_sender: CommandSender | None = None,
        audio_sender: AudioPlaybackSender | None = None,
        unit_velocity_cache: UnitVelocityCache | None = None,
        ptt_cache: PttCache | None = None,
        spu8_cache: Spu8Cache | None = None,
        line_of_sight_cache: LineOfSightCache | None = None,
        look_direction_sender: LookDirectionSender | None = None,
        emitter_tracker: EmitterTracker | None = None,
        mission_start_cache: MissionStartCache | None = None,
        mission_file_cache: MissionFileCache | None = None,
        watched_args_cache: WatchedArgsCache | None = None,
        sight_servo_cache: SightServoCache | None = None,
        arg_read_broker: ArgReadBroker | None = None,
        payload_cache: PayloadCache | None = None,
        ai_pilot_wheel_cache: AiPilotWheelCache | None = None,
        flight_control_cache: FlightControlCache | None = None,
        flight_desired_cache: FlightDesiredCache | None = None,
        debug_buffer: DebugBuffer | None = None,
        wingman_sender: WingmanSender | None = None,
        radio_cache: RadioCache | None = None,
        dcs_install: Path | None = None,
    ) -> None:
        # `world_objects_cache`/`petrovich_indication_cache`/
        # `petrovich_wheel_cache`/`unit_velocity_cache`/`spu8_cache`
        # default to a fresh, never-populated cache rather than being
        # required, so a bare `TelemetryAPIServer(cache, host=...,
        # port=...)` (tests included) works; the corresponding `/latest`
        # endpoint then always answers `null`, and `/ptt/state`'s served
        # `"intercom"` reads as fail-safe-closed against a never-populated
        # `Spu8Cache`. `command_sender`/`audio_sender` default to `None`
        # for the same reason -- `/command/petrovich_search`/`/audio/play`
        # answer `503` rather than crashing when they aren't configured.
        self._cache = cache
        self._world_objects_cache = (
            world_objects_cache
            if world_objects_cache is not None
            else WorldObjectsCache()
        )
        self._petrovich_indication_cache = (
            petrovich_indication_cache
            if petrovich_indication_cache is not None
            else PetrovichIndicationCache()
        )
        self._petrovich_wheel_cache = (
            petrovich_wheel_cache
            if petrovich_wheel_cache is not None
            else PetrovichWheelCache()
        )
        self._unit_velocity_cache = (
            unit_velocity_cache
            if unit_velocity_cache is not None
            else UnitVelocityCache()
        )
        self._ptt_cache = ptt_cache if ptt_cache is not None else PttCache()
        self._spu8_cache = spu8_cache if spu8_cache is not None else Spu8Cache()
        self._line_of_sight_cache = (
            line_of_sight_cache
            if line_of_sight_cache is not None
            else LineOfSightCache()
        )
        self._mission_start_cache = (
            mission_start_cache
            if mission_start_cache is not None
            else MissionStartCache()
        )
        self._mission_file_cache = (
            mission_file_cache if mission_file_cache is not None else MissionFileCache()
        )
        self._watched_args_cache = (
            watched_args_cache if watched_args_cache is not None else WatchedArgsCache()
        )
        self._sight_servo_cache = (
            sight_servo_cache if sight_servo_cache is not None else SightServoCache()
        )
        self._payload_cache = (
            payload_cache if payload_cache is not None else PayloadCache()
        )
        self._ai_pilot_wheel_cache = (
            ai_pilot_wheel_cache
            if ai_pilot_wheel_cache is not None
            else AiPilotWheelCache()
        )
        self._flight_control_cache = (
            flight_control_cache
            if flight_control_cache is not None
            else FlightControlCache()
        )
        self._flight_desired_cache = (
            flight_desired_cache
            if flight_desired_cache is not None
            else FlightDesiredCache()
        )
        # `arg_read_broker` defaults to `None`, same posture as
        # `command_sender`/`audio_sender` above --
        # `/query/read_args` answers `503` rather than crashing when it
        # isn't configured.
        self._arg_read_broker = arg_read_broker
        # Testing aid (`api.debug_routes`): `None` unless `--debug-api`,
        # and then every `/debug/*` path is an ordinary 404.
        self._debug_buffer = debug_buffer
        # `EmitterTracker` defaults to a fresh, never-fed instance -- same
        # "unconfigured answers the empty/default state, never crashes"
        # posture as every other optional cache above, just with no
        # "configured at all" distinction for this one (see `/firing/
        # latest`'s own docstring).
        self._emitter_tracker = (
            emitter_tracker if emitter_tracker is not None else EmitterTracker()
        )
        self._command_sender = command_sender
        self._audio_sender = audio_sender
        self._radio_cache = radio_cache
        self._look_direction_sender = look_direction_sender
        self._wingman_sender = wingman_sender
        self._dcs_install = dcs_install
        self._host = host
        self._port = port
        self._httpd: ThreadingHTTPServer | None = None

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_val: BaseException | None,
        exc_tb: TracebackType | None,
    ) -> None:
        self.close()

    @property
    def port(self) -> int:
        """Bound port. Useful when constructed with `port=0` (OS-assigned)."""
        if self._httpd is None:
            raise RuntimeError("call open() before reading port")
        return int(self._httpd.server_address[1])

    def open(self) -> None:
        """Bind and start listening. Does not block."""
        self._httpd = ThreadingHTTPServer(
            (self._host, self._port),
            _make_handler(
                self._cache,
                self._world_objects_cache,
                self._petrovich_indication_cache,
                self._petrovich_wheel_cache,
                self._command_sender,
                self._audio_sender,
                self._unit_velocity_cache,
                self._ptt_cache,
                self._spu8_cache,
                self._line_of_sight_cache,
                self._look_direction_sender,
                self._emitter_tracker,
                self._mission_start_cache,
                self._mission_file_cache,
                self._watched_args_cache,
                self._sight_servo_cache,
                self._arg_read_broker,
                self._payload_cache,
                self._ai_pilot_wheel_cache,
                self._flight_control_cache,
                self._flight_desired_cache,
                self._debug_buffer,
                self._wingman_sender,
                self._radio_cache,
                self._dcs_install,
            ),
        )
        logger.info("telemetry API listening on %s:%d", self._host, self.port)

    def close(self) -> None:
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._httpd = None

    def serve_forever(self) -> None:
        """Serve requests until `close()` is called from another thread."""
        if self._httpd is None:
            raise RuntimeError("call open() before serve_forever()")
        self._httpd.serve_forever()
