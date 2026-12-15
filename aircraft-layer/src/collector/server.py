"""Local TCP listener that receives Export.lua's telemetry + world-objects +
Petrovich-indication push.

Export.lua is deliberately dumb (plan decision 2): it only ever pushes its
own ownship state (and, since `plans/pb1-perception-logger/plan.md` stage 3,
`LoGetWorldObjects` ground truth, and since that plan's stage 4,
`list_indication(HELPERAI_DEVICE_ID)`'s raw dump) to this local collector
over loopback, and never listens for or answers requests itself. This
server is the other end of that single push connection -- it accepts one
connection at a time from Export.lua running inside the same DCS install,
reads newline-delimited JSON lines, and feeds each parsed line into
whichever of `TelemetryCache`/`WorldObjectsCache`/`PetrovichIndicationCache`
matches its shape.

All line kinds share one connection and one JSON-lines wire format but have
distinct shapes: a telemetry line is a flat object with a top-level `"x"`
key; a world-objects line has a top-level `"objects"` key instead; a
Petrovich-indication line has a top-level `"indication"` key instead; a
Petrovich-wheel line (BL-6, `plans/bl6-commands-inspect-adapt/plan.md`) has
a top-level `"wheel"` key instead; a push-to-talk line has a top-level
`"ptt"` key instead; a SPU-8 intercom-state line (`plans/spu8-intercom/
plan.md` Stage 1) has a top-level `"net1"` key instead; the continuous
watched-cockpit-arg line (`plans/effector-sequences/plan.md` Stage 4,
replacing the old 9K113 cockpit-switch feed) has a top-level `"watch_id"`
key instead, and a one-shot read reply has a top-level `"read_id"` key
instead (see `schema.TelemetrySample`/`schema.WorldObjectsSnapshot`/
`schema.PetrovichIndicationSample`/`schema.PetrovichWheelSample`/
`schema.PttSample`/`schema.Spu8Sample`/`schema.WatchedArgsState`). The
ownship loadout line (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage
4) has a top-level `"stations"` key instead (`schema.PayloadSample`). The
AI-pilot-wheel status line (`plans/flight-control/plan.md`, BL-16 mode 2,
Stage P1) has a top-level `"apw_parked_active"` key instead
(`schema.AiPilotWheelState`); the push-to-talk line's own `"ptt_op"`
field (same plan, Stage P-ICS) is additive on the existing `"ptt"` line,
not a new kind. The flight-control status line (BL-16 mode 1, Stage M1)
has a top-level `"fc_mode"` key instead (`schema.FlightControlState`). An
old `Export.lua`'s cockpit-switch line (top-level
`"missl_pw"` key) is dropped at DEBUG rather than parsed -- that feed no
longer exists on this side. `_handle_line` distinguishes them
by that key's presence before parsing, rather than trying each parser in
turn and falling back on failure -- a genuinely malformed line of any kind
should be logged and dropped once, not misattributed to the wrong schema's
error message.

This module is intentionally thin. Its correctness against a real Export.lua
is validated by the live DCS mission test (plan stage 3), not by unit tests
-- the parsing and caching logic it delegates to (`schema.TelemetrySample`,
`schema.WorldObjectsSnapshot`, `schema.PetrovichIndicationSample`,
`TelemetryCache`, `WorldObjectsCache`, `PetrovichIndicationCache`) is what's
unit-tested.
"""

from __future__ import annotations

import json
import logging
import socket
import time
from types import TracebackType
from typing import Self

from collector.arg_read_broker import ArgReadBroker
from collector.cache import (
    AiPilotWheelCache,
    FlightControlCache,
    FlightDesiredCache,
    PayloadCache,
    PetrovichIndicationCache,
    PetrovichWheelCache,
    PttCache,
    SightServoCache,
    Spu8Cache,
    TelemetryCache,
    WatchedArgsCache,
    WorldObjectsCache,
)
from collector.debug_buffer import DebugBuffer
from schema import (
    AiPilotWheelParseError,
    AiPilotWheelState,
    FlightControlParseError,
    FlightControlState,
    FlightDesiredParseError,
    FlightDesiredState,
    PayloadParseError,
    PayloadSample,
    PetrovichIndicationParseError,
    PetrovichIndicationSample,
    PetrovichWheelParseError,
    PetrovichWheelSample,
    PttParseError,
    PttSample,
    SightServoParseError,
    SightServoState,
    Spu8ParseError,
    Spu8Sample,
    TelemetryParseError,
    TelemetrySample,
    WatchedArgsParseError,
    WatchedArgsState,
    WorldObjectParseError,
    WorldObjectsSnapshot,
)

logger = logging.getLogger(__name__)


#: Wire-format version this collector expects the deployed `Export.lua` to
#: report on connect. Bump BOTH this and `EXPORT_SCRIPT_VERSION` in
#: `aircraft-layer/dcs-export/Export.lua` in the same commit whenever the wire
#: format changes.
#:
#: Export.lua is deployed by *copying* into `Saved Games\DCS\Scripts\`, so the
#: running copy can lag this repository silently and indefinitely. On
#: 2026-09-21 a sortie ran an `Export.lua` predating the `is_ownship` flag
#: (shipped 2026-09-09): ownship was evaluated as a detection candidate on
#: every poll, 4113 times in one flight, and a Windows probe plus an hour of
#: tracing went into a bug that did not exist in the code. A mismatch warning
#: costs one log line and makes that failure loud instead of invisible.
#: Bumped again 2026-10-22 ("...22c", `plans/9k113-sight-pointing/
#: plan.md`, BL-B80 re-plan v2) for the non-additive `sight_target`
#: reshape, the dropped `sight_az`/`sight_elev` fields, the three new
#: lamp fields, and the new `sight_servo` status line -- see `Export.
#: lua`'s own matching comment on `EXPORT_SCRIPT_VERSION`.
#: Bumped again 2026-10-24 (`plans/effector-sequences/plan.md` Stage 4) for
#: a **non-additive** reshape: `push_cockpit_switch_state` and its wire
#: key "missl_pw" are removed entirely (an old `Export.lua`'s cockpit-
#: switch line is now dropped at DEBUG rather than parsed), replaced by
#: two new inbound ops (`watch_args`, `read_args`) and two new line kinds
#: (`"watch_id"`, `"read_id"`).
#: Bumped again 2026-10-29 (`[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md`
#: Stage 4) for the new ownship-loadout line (wire key `"stations"`) --
#: additive only (an old deployed script keeps working, it just never
#: sends a `"stations"` line, and `PayloadCache` stays empty).
#: Bumped again 2026-10-30 (`[[BL-B104]]` Stage 1) for the additive
#: `category`/`subcategory` fields on world-object samples. The Lua side
#: was bumped in that commit and this side was not, so every session
#: warned of a mismatch against a correctly deployed script;
#: `tests/test_export_lua_constants_parity.py` now checks the pair.
#: Bumped again 2026-11-15 (`plans/flight-control/plan.md` Stage P-ICS,
#: BL-16 mode 2) for the push-to-talk line's new `"ptt_op"` field --
#: additive only, same reasoning.
#: Bumped again the same day, "...15b" (Stage P1) for the new per-frame
#: AI-pilot-wheel status line (wire key `"apw_parked_active"`) --
#: additive only, same reasoning.
#: Bumped again 2026-11-16 (`plans/flight-control/plan.md`, "Revised
#: 2026-11-16" takeover/stabilisation revision) for the AI-pilot-wheel
#: line's four new fields (`"apw_arg852"`/`"apw_arg952"`/`"apw_takeover_
#: stage"`/`"apw_correction_path"`) **and** a non-additive reshape of
#: `"apw_last_press"`'s own vocabulary -- see `Export.lua`'s own matching
#: comment on `EXPORT_SCRIPT_VERSION`.
#: Bumped again the same day, "...16b" (`[[AC-B12]]`, `plans/
#: ac-b12-export-modules/plan.md`, main-loop decision on the review):
#: the module split itself changes no wire field, but U1 made this
#: version string the whole deployment-staleness check for the new
#: multi-file `Scripts\Petrobrain\` deploy, which only works if the
#: string changes whenever the deployed file set does -- before this
#: bump, a deploy that missed the split reported the identical string as
#: a correctly split one.
#: "...16c" (fix/ai-wheel-pilot-seat-gate): the AI-wheel seat gate,
#: plus `apw_seat`/`apw_cam_fwd_m` on the AI-pilot-wheel line.
#: "...16d" (BL-16 Stage P2a/P2b merge): the goal channel and HVRT
#: translate, adding `apw_goal_progress`/`apw_goal_seq` to the
#: AI-pilot-wheel line -- see `Export.lua`'s own matching comment.
#: "...16e" (review-fix round, `plans/flight-control/review-p2.md`): the
#: HVRT mode-cycle bound/retry and the goal-channel-vs-HVRT arbitration
#: fix -- no new wire field, but `"param"` can now read `null` on a
#: message that also carries a non-null `"hvrt_direction"` where a
#: pre-fix pairing could see both meaningful at once -- see `Export.
#: lua`'s own matching comment.
#: Bumped again 2026-11-18 (`plans/flight-control/plan.md`, "Revised
#: 2026-11-18 -- mode 1 (unparked, raw axes) re-cut", Stage M1) for the
#: new per-frame flight-control status line (wire key `"fc_mode"`) and
#: the new `flight_control` inbound command op -- additive only, same
#: reasoning as the AI-pilot-wheel bumps above.
#: Bumped again 2026-11-20 (BL-16 sortie, `docs/acceptance/
#: 2026-11-20-sortie-feedback.md`, `plans/flight-control/debug.md`) for
#: the new `commands.lua` "reset" op (body-layer's own process-start
#: reset) and the matching `"fc_reset_epoch"`/`"apw_reset_epoch"` fields
#: on the flight-control/AI-pilot-wheel status lines -- additive only,
#: same reasoning as every other additive bump above.
#: Bumped again, "...20b" (`plans/flight-desired-state/plan.md`, BL-16
#: Stages 1-2) for the new per-frame flight-desired status line (wire
#: key `"fd_mode"`), the new `flight_lease` inbound op, and the removed
#: `flight_control` `"arm"` command -- a pre-fix collector talking to a
#: post-fix `Export.lua` would log a version mismatch, which is the
#: point (`Export.lua`'s own matching comment).
#: Bumped again, "...20c" (BL-16 Stage 3, same plan) for the retired
#: `flight_control` op (replaced by the numbered `flight` op), the new
#: `fd_epoch`/`fd_last_seq`/`fd_acks` fields on the flight-desired
#: status line, and the `fc_mode` line's own dropped `fc_goal_*`/`fc_
#: take_seq`/`fc_goal_seq`/`fc_last_cmd_seq` fields.
#: Bumped 2026-12-04 for the debug API's two lines ("ft", "dbg_ack") and
#: its two ops (`debug_pulse`, `debug_profile`) -- testing aid, additive.
#: Bumped 2026-12-05 (BL-B154 Stage 1 continuation): no wire field changes,
#: but four deployed `Petrobrain/` modules changed and one was added
#: without a bump in Stage 1; this string is the whole staleness check.
#: Bumped "...05b" (BL-B154 amendment 5): three deployed modules changed, no wire field.
#: Bumped "...05c" (BL-B154 amendment 6): the same three modules changed, no wire field.
#: Bumped "2026-12-06a" (BL-B154 amendment 7): the same three modules changed, no wire field.
#: Bumped "2026-12-06b" (BL-B154 amendment 8): two deployed modules changed, no wire field.
#: Bumped "2026-12-07a" (BL-B154 amendment 9): three deployed modules changed, no wire field.
#: Bumped "2026-12-07b": the one law's ground slow-down bound, 140 -> 100 km/h; no wire field.
#: Bumped "2026-12-07c" (BL-B154 amendment 10): three deployed modules changed, no wire field.
#: Bumped "2026-12-07d" (BL-B154 amendment 10a): two deployed modules changed, no wire field.
#: Bumped "2026-12-07e" (BL-B154, card 9: a commanded climb is not ground): two deployed modules
#: changed, no wire field.
#: Bumped "2026-12-08a" (BL-B154 amendment 11: the lost link hands back): one deployed module
#: changed, no wire field.
#: Bumped "2026-12-08b" (BL-B154 amendment 12a: full climbs at the best-climb speed): three
#: deployed modules changed, no wire field.
#: Bumped "2026-12-11a" (BL-B154 amendment 13: the 280 km/h bound on the speed goal): one
#: deployed module changed, no wire field.
#: Bumped "2026-12-11b" (BL-B154 amendment 14: slow flight and hover): four deployed modules
#: changed, no wire field.
#: Bumped "2026-12-11c" (BL-B154 amendment 15: card 12's fix): four deployed modules changed,
#: no wire field.
#: Bumped "2026-12-15" (BL-B154 Stage 8: today's flight law removed, the one law flies every
#: take): four deployed modules and Export.lua changed; the status line loses `fc_law_kind`,
#: `fc_terrain_w_floor` and `fc_speed_giving`, and the trace 55 fields.
EXPECTED_EXPORT_VERSION = "2026-12-15"
#: Bumped 2026-10-05 (`plans/spu8-intercom/plan.md` Stage 1) for the new
#: SPU-8 intercom state feed (args 377/664/457, wire key "net1") -- an
#: additive wire-format change (an old deployed script keeps working, it
#: just never sends a "net1" line, so `Spu8Cache` stays empty and
#: downstream gating/volume default to their documented fail-safe/
#: backward-compatible values), but the version string still moves per
#: this file's own version-bump rule.
#: Bumped again 2026-09-22 (`b` suffix, `plans/movement-detection/plan.md`
#: Stage 1) for the `unit_name` field added to `WorldObjectSample` -- the
#: join key the unit-velocity feed needs (see `schema/world_objects.py`'s
#: docstring). Additive-only (an old deployed script keeps working, it just
#: never sends `unit_name`, and the schema tolerates its absence), but the
#: version string still moves so a stale-Export.lua sortie's `dcs.log`
#: reflects that this field cannot be trusted yet -- same "make the mismatch
#: loud" reasoning as the paragraph above, not a claim that this specific
#: change is unsafe to skip.
#: Bumped again 2026-10-21 (`plans/9k113-effectors/plan.md`, BL-B66 Stage 1)
#: for the new cockpit-switch state feed (args 773/761/885/955/886/673,
#: wire key "missl_pw") and the new `cockpit_switch` inbound command op --
#: additive only, same reasoning as the two bumps above.
#: Bumped again the same day (`"b"` suffix, BL-B66 Stage 4b) for two more
#: fields on that same feed: args 874/876 (`sight_az`/`sight_elev`, the
#: sight's own actual-position readback) -- additive only, same reasoning.
#: Bumped again 2026-10-22 (`plans/9k113-sight-pointing/plan.md`, BL-B80)
#: for the new `sight_target` inbound command op (the 9K113 pointing
#: channel) -- additive only, same reasoning.
#: Loopback-only by design -- Export.lua and the collector run on the same
#: Windows box (plan decision 2); nothing outside this machine should be able
#: to push telemetry samples.
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7790

#: Sleep before retrying `accept()` after an unexpected `OSError` (see
#: `serve_forever`'s own docstring) -- a persistent failure then degrades to
#: a slow retry loop instead of a hot CPU spin, and this is deliberately
#: coarser than any latency budget in this pipeline: the point is to stop
#: burning CPU on a channel that isn't recovering, not to bound recovery
#: time tightly.
_ACCEPT_ERROR_BACKOFF_S = 1.0


class CollectorServer:
    """Accepts a single local Export.lua connection and feeds a cache."""

    def __init__(
        self,
        cache: TelemetryCache,
        world_objects_cache: WorldObjectsCache,
        petrovich_indication_cache: PetrovichIndicationCache,
        petrovich_wheel_cache: PetrovichWheelCache,
        # Optional so every existing construction site -- and every test
        # that does not care about the trigger -- keeps working unchanged.
        # A collector without a PTT cache simply drops ptt lines, which is
        # the correct behaviour for one: nothing downstream is listening.
        ptt_cache: PttCache | None = None,
        # Same optional-cache reasoning as ptt_cache above: a collector
        # without a Spu8Cache simply drops "net1" lines.
        spu8_cache: Spu8Cache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # SightServoCache simply drops "servo_mode" lines.
        sight_servo_cache: SightServoCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # WatchedArgsCache simply drops "watch_id" lines -- replaces
        # cockpit_switch_cache above (`plans/effector-sequences/plan.md`
        # Stage 4, decided "remove").
        watched_args_cache: WatchedArgsCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # PayloadCache simply drops "stations" lines.
        payload_cache: PayloadCache | None = None,
        # Same optional-cache reasoning again: a collector without an
        # AiPilotWheelCache simply drops "apw_parked_active" lines
        # (`plans/flight-control/plan.md`, BL-16 mode 2, Stage P1).
        ai_pilot_wheel_cache: AiPilotWheelCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # FlightControlCache simply drops "fc_mode" lines (`plans/
        # flight-control/plan.md`, BL-16 mode 1, Stage M1).
        flight_control_cache: FlightControlCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # FlightDesiredCache simply drops "fd_mode" lines (`plans/
        # flight-desired-state/plan.md`, BL-16 Stages 1-2).
        flight_desired_cache: FlightDesiredCache | None = None,
        # Not optional, unlike every cache above -- a collector with no
        # `ArgReadBroker` simply drops "read_id" lines (the one-shot read
        # reply has nowhere to go without it), same posture as a `None`
        # optional cache, but this one is always constructed by `__main__.
        # py` alongside the broker's own `read()` caller (`api.server`'s
        # `/query/read_args` handler), so it is kept required rather than
        # adding a fourth way to express "not configured".
        arg_read_broker: ArgReadBroker | None = None,
        # Testing aid (`collector.debug_buffer`): `None` unless the
        # collector runs with `--debug-api`; "ft"/"dbg_ack" lines are then
        # dropped quietly.
        debug_buffer: DebugBuffer | None = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
    ) -> None:
        self._cache = cache
        self._world_objects_cache = world_objects_cache
        self._petrovich_indication_cache = petrovich_indication_cache
        self._petrovich_wheel_cache = petrovich_wheel_cache
        self._ptt_cache = ptt_cache
        self._spu8_cache = spu8_cache
        self._watched_args_cache = watched_args_cache
        self._arg_read_broker = arg_read_broker
        self._sight_servo_cache = sight_servo_cache
        self._payload_cache = payload_cache
        self._ai_pilot_wheel_cache = ai_pilot_wheel_cache
        self._flight_control_cache = flight_control_cache
        self._flight_desired_cache = flight_desired_cache
        self._debug_buffer = debug_buffer
        self._host = host
        self._port = port
        self._socket: socket.socket | None = None
        # Set as the *first* statement of close(), before the socket is
        # actually closed -- see close()'s own comment for why the ordering
        # matters.
        self._shutting_down = False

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

    def open(self) -> None:
        """Bind and start listening. Does not block."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind((self._host, self._port))
        sock.listen(1)
        self._socket = sock
        logger.info("collector listening on %s:%d", self._host, self._port)

    def close(self) -> None:
        # Set *before* the socket is actually closed -- a blocked accept()
        # on another thread can only observe this closure after the
        # syscall below runs, so the flag write happens-before the OSError
        # it is meant to explain. See serve_forever()'s docstring for why
        # inferring shutdown from self._socket's value instead (the
        # previous approach) is not safe here.
        self._shutting_down = True
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def serve_forever(self) -> None:
        """Accept connections and feed the cache until interrupted.

        Export.lua connects once per mission (it reconnects in
        `LuaExportStart`/`LuaExportStop`), so this loop re-accepts after each
        disconnect rather than exiting.

        **`accept()` itself is guarded, not just `_handle_connection`.**
        Before this, an `OSError` from `accept()` (as opposed to from a
        connection already in hand) was unguarded -- structurally the same
        gap as the silent daemon-thread death found in the watch-reporting
        review, and named as latent hardening in the 2026-09-26 security
        review (no live trigger found, but the same shape cost a whole
        sortie once already on this project). A caught error that just
        loops back to `accept()` immediately would trade a dead thread for
        a hot CPU spin with no operator-visible signal, which is not
        obviously better -- so this logs at `ERROR` (visible in a default,
        non-`--debug` run, unlike every other line this module logs) and
        backs off `_ACCEPT_ERROR_BACKOFF_S` before retrying, so a persistent
        failure shows up in the collector's own log as a repeating `ERROR`
        line instead of either silence or a busy loop.

        `close()` from another thread also unblocks a pending `accept()`
        with an `OSError` -- that is the intended shutdown path, not a
        failure, and is distinguished from a real failure by the explicit
        `self._shutting_down` flag, **not** by inferring intent from
        `self._socket`'s value. `close()` does `self._socket.close()` then
        `self._socket = None` as two separate statements; a blocked
        `accept()` can raise from the `close()` call while `self._socket`
        still holds the (now-closed) old socket object, so checking
        `self._socket is None` in the `except` block below races that
        second statement -- confirmed live (not theoretical) to
        misclassify a clean shutdown as a failure on most runs. `close()`
        sets `self._shutting_down = True` as its *first* statement, before
        the socket is actually closed, so that flag's write always
        happens-before the `OSError` it is checked against. The socket
        used for each `accept()` call is still captured into a local
        (`sock`) at the top of the loop -- `close()` can flip `self._socket`
        to `None` on another thread at any point, so re-reading that
        attribute (as opposed to the separate `_shutting_down` flag) after
        the exception fires would risk calling `.accept()` on `None` on the
        very next iteration.
        """
        if self._socket is None:
            raise RuntimeError("call open() before serve_forever()")
        while True:
            sock = self._socket
            if sock is None:
                # close() ran on another thread since the previous
                # iteration -- intended shutdown, not a failure.
                return
            try:
                conn, addr = sock.accept()
            except OSError:
                if self._shutting_down:
                    # close() ran on another thread -- intended shutdown,
                    # not a failure.
                    return
                logger.exception(
                    "collector accept() failed unexpectedly -- Export.lua "
                    "ingest is stalled until this recovers; retrying in "
                    "%.1fs",
                    _ACCEPT_ERROR_BACKOFF_S,
                )
                time.sleep(_ACCEPT_ERROR_BACKOFF_S)
                continue
            logger.info("Export.lua connected from %s", addr)
            try:
                self._handle_connection(conn)
            except OSError:
                logger.warning(
                    "Export.lua connection from %s dropped abruptly",
                    addr,
                    exc_info=True,
                )
            finally:
                conn.close()
                logger.info("Export.lua connection from %s closed", addr)

    def _handle_connection(self, conn: socket.socket) -> None:
        buffered = ""
        while True:
            chunk = conn.recv(4096)
            if not chunk:
                return
            buffered += chunk.decode("utf-8", errors="replace")
            while "\n" in buffered:
                line, buffered = buffered.split("\n", 1)
                self._handle_line(line)

    def _handle_line(self, line: str) -> None:
        stripped = line.strip()
        if not stripped:
            return
        if not stripped.startswith('{"ft"'):  # ~30 trace lines a second
            logger.debug("received line: %r", line)

        try:
            data = json.loads(stripped)
        except json.JSONDecodeError:
            logger.warning("dropping malformed (non-JSON) line: %r", line)
            return
        if not isinstance(data, dict):
            logger.warning("dropping non-object line: %r", line)
            return

        # Debug API lines (`Petrobrain/debug_api.lua`, testing aid): ahead
        # of every other kind, never a telemetry fallthrough.
        if "ft" in data:
            trace_line = data.get("ft")
            if self._debug_buffer is not None and isinstance(trace_line, str):
                self._debug_buffer.push_trace_line(trace_line)
            return
        if "dbg_ack" in data:
            ack_text = data.get("dbg_ack")
            if isinstance(ack_text, str):
                logger.info("debug-api: %s", ack_text)
                if self._debug_buffer is not None:
                    self._debug_buffer.push_ack(ack_text)
            return

        if "export_version" in data:
            reported = str(data.get("export_version"))
            if reported == EXPECTED_EXPORT_VERSION:
                logger.info("Export.lua wire-format version %s (matches)", reported)
            else:
                logger.warning(
                    "Export.lua VERSION MISMATCH: deployed copy reports %s, this "
                    "collector expects %s. The deployed script is a COPY in "
                    "Saved Games\\DCS\\Scripts\\ and may be stale -- re-copy it "
                    "from aircraft-layer/dcs-export/Export.lua. Data from this "
                    "session may be missing fields this collector assumes.",
                    reported,
                    EXPECTED_EXPORT_VERSION,
                )
            # `plans/effector-sequences/plan.md` Stage 4: a version line
            # means a new Export.lua session (mission start/restart, or a
            # reconnect) whose watched set was reset -- clearing turns the
            # cache's stale pre-restart line into `None`, which is what
            # tells body-layer to re-send its `watch_args` install.
            if self._watched_args_cache is not None:
                self._watched_args_cache.clear()
            # Debug 2026-11-30 (`plans/flight-lift-vector/
            # debug-2026-11-30-sau-restart-2.md`) -- the same reasoning
            # applies to these three "latest of one" mode/status caches:
            # none of them is otherwise reset on a new Export.lua session,
            # so each kept serving the *previous* mission's last-known
            # sample as "/latest" until this session's own first per-frame
            # push happened to overwrite it. For `flight_desired_cache`
            # specifically, that stale `fd_mode` reading is what raced
            # body-layer's freshly-reset belief mirror and fired a mode-
            # authority edge (the SAU channel effector sequences) for a
            # change that never actually happened this mission.
            if self._ai_pilot_wheel_cache is not None:
                self._ai_pilot_wheel_cache.clear()
            if self._flight_control_cache is not None:
                self._flight_control_cache.clear()
            if self._flight_desired_cache is not None:
                self._flight_desired_cache.clear()
            return

        if "objects" in data:
            try:
                snapshot = WorldObjectsSnapshot.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except WorldObjectParseError:
                logger.warning("dropping malformed world-objects line: %r", line)
                return
            logger.debug("parsed world-objects snapshot: %r", snapshot)
            self._world_objects_cache.push(snapshot)
            return

        if "indication" in data:
            try:
                indication_sample = PetrovichIndicationSample.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except PetrovichIndicationParseError:
                logger.warning("dropping malformed petrovich-indication line: %r", line)
                return
            logger.debug("parsed petrovich-indication sample: %r", indication_sample)
            self._petrovich_indication_cache.push(indication_sample)
            return

        if "ptt" in data:
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind is: a line carrying "ptt" is never a
            # telemetry sample, and letting it reach TelemetrySample.
            # from_dict would log it as malformed.
            try:
                ptt_sample = PttSample.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except PttParseError:
                logger.warning("dropping malformed ptt line: %r", line)
                return
            logger.debug("parsed ptt sample: %r", ptt_sample)
            if self._ptt_cache is not None:
                self._ptt_cache.push(ptt_sample)
            return

        if "wheel" in data:
            try:
                wheel_sample = PetrovichWheelSample.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except PetrovichWheelParseError:
                logger.warning("dropping malformed petrovich-wheel line: %r", line)
                return
            logger.debug("parsed petrovich-wheel sample: %r", wheel_sample)
            self._petrovich_wheel_cache.push(wheel_sample)
            return

        if "net1" in data:
            # Ahead of the telemetry fallthrough for the same reason the
            # "ptt" branch above is.
            try:
                spu8_sample = Spu8Sample.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except Spu8ParseError:
                logger.warning("dropping malformed spu8 line: %r", line)
                return
            logger.debug("parsed spu8 sample: %r", spu8_sample)
            if self._spu8_cache is not None:
                self._spu8_cache.push(spu8_sample)
            return

        if "missl_pw" in data:
            # That feed no longer exists on this side (`plans/
            # effector-sequences/plan.md` Stage 4, decided "remove") --
            # an old deployed Export.lua's cockpit-switch line is dropped
            # at DEBUG rather than misreported as malformed telemetry,
            # same posture as every other VERSION-MISMATCH-era removal.
            logger.debug(
                "dropping cockpit-switch line from an old Export.lua: %r", line
            )
            return

        if "watch_id" in data:
            # `plans/effector-sequences/plan.md` Stage 4 -- the continuous
            # watched-args feed, replacing the cockpit-switch line above.
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
            try:
                watched_sample = WatchedArgsState.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except WatchedArgsParseError:
                logger.warning("dropping malformed watched-args line: %r", line)
                return
            logger.debug("parsed watched-args sample: %r", watched_sample)
            if self._watched_args_cache is not None:
                self._watched_args_cache.push(watched_sample)
            return

        if "read_id" in data:
            # The one-shot read reply (S4.2) -- routed straight to the
            # broker, never cached, since it answers exactly one waiting
            # `ArgReadBroker.read()` call and nothing else ever reads it.
            if self._arg_read_broker is not None:
                self._arg_read_broker.handle_reply_line(data)
            return

        if "servo_mode" in data:
            # `[[BL-B80]]` v2 -- ahead of the telemetry fallthrough for
            # the same reason every other named kind above is.
            try:
                sight_servo_sample = SightServoState.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except SightServoParseError:
                logger.warning("dropping malformed sight-servo line: %r", line)
                return
            logger.debug("parsed sight-servo sample: %r", sight_servo_sample)
            if self._sight_servo_cache is not None:
                self._sight_servo_cache.push(sight_servo_sample)
            return

        if "stations" in data:
            # `[[BL-B67]]`, `plans/bl-b67-atgm-run/plan.md` Stage 4 --
            # ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
            try:
                payload_sample = PayloadSample.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except PayloadParseError:
                logger.warning("dropping malformed payload line: %r", line)
                return
            logger.debug("parsed payload sample: %r", payload_sample)
            if self._payload_cache is not None:
                self._payload_cache.push(payload_sample)
            return

        if "apw_parked_active" in data:
            # `plans/flight-control/plan.md`, BL-16 mode 2, Stage P1 --
            # ahead of the telemetry fallthrough for the same reason
            # every other named kind above is.
            try:
                ai_pilot_wheel_sample = AiPilotWheelState.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except AiPilotWheelParseError:
                logger.warning("dropping malformed ai-pilot-wheel line: %r", line)
                return
            logger.debug("parsed ai-pilot-wheel sample: %r", ai_pilot_wheel_sample)
            if self._ai_pilot_wheel_cache is not None:
                self._ai_pilot_wheel_cache.push(ai_pilot_wheel_sample)
            return

        if "fc_mode" in data:
            # `plans/flight-control/plan.md`, BL-16 mode 1, Stage M1 --
            # ahead of the telemetry fallthrough for the same reason
            # every other named kind above is.
            try:
                flight_control_sample = FlightControlState.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except FlightControlParseError:
                logger.warning("dropping malformed flight-control line: %r", line)
                return
            logger.debug("parsed flight-control sample: %r", flight_control_sample)
            if self._flight_control_cache is not None:
                self._flight_control_cache.push(flight_control_sample)
            return

        if "fd_mode" in data:
            # `plans/flight-desired-state/plan.md`, BL-16 Stages 1-2 --
            # ahead of the telemetry fallthrough for the same reason
            # every other named kind above is.
            try:
                flight_desired_sample = FlightDesiredState.from_dict(
                    data, received_wall_clock_s=time.time()
                )
            except FlightDesiredParseError:
                logger.warning("dropping malformed flight-desired line: %r", line)
                return
            logger.debug("parsed flight-desired sample: %r", flight_desired_sample)
            if self._flight_desired_cache is not None:
                self._flight_desired_cache.push(flight_desired_sample)
            return

        try:
            sample = TelemetrySample.from_dict(data, received_wall_clock_s=time.time())
        except TelemetryParseError:
            logger.warning("dropping malformed telemetry line: %r", line)
            return
        logger.debug("parsed sample: %r", sample)
        self._cache.push(sample)
