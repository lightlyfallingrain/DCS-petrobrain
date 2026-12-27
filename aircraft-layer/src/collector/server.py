"""Local TCP listener that receives Export.lua's push lines.

Export.lua is deliberately dumb: it pushes its own state (ownship
telemetry, `LoGetWorldObjects` ground truth, raw indication dumps, cockpit
args, status lines) to this local collector over loopback; commands
reach it separately, on its own UDP listener (`collector.command_sender`),
and a one-shot read reply comes back on this connection. This server is the
other end of that single push connection -- it accepts one connection at
a time from Export.lua running inside the same DCS install, reads
newline-delimited JSON lines, and feeds each parsed line into the cache
that matches its shape.

All line kinds share one connection and one JSON-lines wire format but have
distinct shapes, told apart by one top-level key: `"x"` telemetry,
`"objects"` world objects, `"indication"` Petrovich indication, `"wheel"`
Petrovich wheel, `"ptt"` push-to-talk (with an additive `"ptt_op"`
field), `"net1"` SPU-8 intercom state, `"watch_id"` watched cockpit args,
`"read_id"` one-shot read reply, `"servo_mode"` sight servo, `"stations"`
ownship loadout, `"apw_parked_active"` AI-pilot wheel, `"fc_mode"` flight
control, `"fd_mode"` flight desired (see the matching `schema` types). An
old `Export.lua`'s cockpit-switch line (top-level `"missl_pw"` key) is
dropped at DEBUG rather than parsed. `_handle_line` distinguishes kinds by
that key's presence before parsing, rather than trying each parser in turn
and falling back on failure -- a genuinely malformed line of any kind
should be logged and dropped once, not misattributed to the wrong schema's
error message.

This module is intentionally thin. Its correctness against a real Export.lua
is validated by a live DCS mission, not by unit tests -- the parsing and
caching logic it delegates to (`schema.*`, `collector.cache`) is what's
unit-tested.
"""

from __future__ import annotations

import json
import logging
import socket
import time
from collections.abc import Callable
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
from collector.cockpit_events import launch_authorized_event
from collector.debug_buffer import DebugBuffer
from collector.radio_cache import RadioCache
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
from schema.radio import resolve_radio

logger = logging.getLogger(__name__)


#: Wire-format version this collector expects the deployed `Export.lua` to
#: report on connect. Bump BOTH this and `EXPORT_SCRIPT_VERSION` in
#: `aircraft-layer/dcs-export/Export.lua` in the same commit whenever the
#: wire format or any deployed `Petrobrain/` module changes
#: (`tests/test_export_lua_constants_parity.py` checks the pair).
#:
#: Export.lua is deployed by *copying* into `Saved Games\DCS\Scripts\`, so the
#: running copy can lag this repository silently and indefinitely. A stale
#: copy once cost an hour of tracing a bug that did not exist in the code.
#: This string is the whole deployment-staleness check for the multi-file
#: `Scripts\Petrobrain\` deploy, so it must change whenever the deployed
#: file set does; a mismatch warning costs one log line and makes that
#: failure loud instead of invisible.
EXPECTED_EXPORT_VERSION = "2026-12-27"
#: Loopback-only by design -- Export.lua and the collector run on the same
#: Windows box; nothing outside this machine should be able to push
#: telemetry samples.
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
        # WatchedArgsCache simply drops "watch_id" lines.
        watched_args_cache: WatchedArgsCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # PayloadCache simply drops "stations" lines.
        payload_cache: PayloadCache | None = None,
        # Same optional-cache reasoning again: a collector without an
        # AiPilotWheelCache simply drops "apw_parked_active" lines.
        ai_pilot_wheel_cache: AiPilotWheelCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # FlightControlCache simply drops "fc_mode" lines.
        flight_control_cache: FlightControlCache | None = None,
        # Same optional-cache reasoning again: a collector without a
        # FlightDesiredCache simply drops "fd_mode" lines.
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
        # `None` unless `--body-events-url` is given; "launch_authorized"
        # lines are then dropped quietly.
        on_cockpit_event: Callable[[dict[str, object]], None] | None = None,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        radio_cache: RadioCache | None = None,
    ) -> None:
        self._cache = cache
        self._world_objects_cache = world_objects_cache
        self._petrovich_indication_cache = petrovich_indication_cache
        self._petrovich_wheel_cache = petrovich_wheel_cache
        self._ptt_cache = ptt_cache
        self._spu8_cache = spu8_cache
        self._radio_cache = radio_cache
        self._watched_args_cache = watched_args_cache
        self._arg_read_broker = arg_read_broker
        self._sight_servo_cache = sight_servo_cache
        self._payload_cache = payload_cache
        self._ai_pilot_wheel_cache = ai_pilot_wheel_cache
        self._flight_control_cache = flight_control_cache
        self._flight_desired_cache = flight_desired_cache
        self._debug_buffer = debug_buffer
        self._on_cockpit_event = on_cockpit_event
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
        # inferring shutdown from self._socket's value instead is not safe.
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
        An unguarded `OSError` from `accept()` would silently kill this
        daemon thread. A caught error that just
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
        second statement (confirmed live to misclassify a clean shutdown
        as a failure on most runs). `close()`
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
                if self._radio_cache is not None:
                    self._radio_cache.clear()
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
            # A version line means a new Export.lua session (mission
            # start/restart, or a reconnect) whose watched set was reset --
            # clearing turns the cache's stale pre-restart line into `None`,
            # which is what tells body-layer to re-send its `watch_args`
            # install.
            if self._watched_args_cache is not None:
                self._watched_args_cache.clear()
            # The same applies to these three "latest of one" mode/status
            # caches: none is otherwise reset on a new Export.lua session,
            # so each would keep serving the *previous* mission's last-known
            # sample as "/latest" until this session's own first per-frame
            # push overwrote it. A stale `fd_mode` would race body-layer's
            # freshly-reset belief mirror and fire a mode-authority edge
            # (the SAU channel effector sequences) for a change that never
            # happened this mission.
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

        if "launch_authorized" in data:
            event = launch_authorized_event(data)
            if event is None:
                logger.warning("dropping malformed launch_authorized line: %r", line)
                return
            logger.info("launch_authorized: lamp lit since t=%.3f", event["lit_since"])
            if self._on_cockpit_event is not None:
                self._on_cockpit_event(event)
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

        if "radio_aircraft" in data:
            if self._radio_cache is not None:
                self._radio_cache.push(resolve_radio(data))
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
            # That feed no longer exists on this side -- an old deployed
            # Export.lua's cockpit-switch line is dropped at DEBUG rather
            # than misreported as malformed telemetry.
            logger.debug(
                "dropping cockpit-switch line from an old Export.lua: %r", line
            )
            return

        if "watch_id" in data:
            # The continuous watched-args feed. Ahead of the telemetry
            # fallthrough for the same reason every other named kind above
            # is.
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
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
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
            # Ahead of the telemetry fallthrough for the same reason every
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
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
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
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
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
            # Ahead of the telemetry fallthrough for the same reason every
            # other named kind above is.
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
