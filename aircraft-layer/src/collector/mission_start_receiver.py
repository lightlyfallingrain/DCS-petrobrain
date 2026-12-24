"""Collector-side receiver for the mission-start channel.

Structurally mirrors `unit_velocity_receiver.UnitVelocityReceiver` --
`petrobrain-mission-start-hook.lua` sends one UDP datagram per
`onSimulationStart` firing (one-shot per mission start, not a per-poll
feed) to this receiver over loopback, which pushes it into a
`MissionStartCache`. Same open()/serve_forever()/close() lifecycle, meant
to run on its own background thread (`collector/__main__.py`).

Wire format, one JSON object per datagram (matches `schema.mission_start.
MissionStartEvent.from_dict`):

    {"sequence": <int>, "theatre": "<string>"|null,
     "qnh": <number>|null, "atmosphere_type": <int>|null,
     "mission_path": "<string>"|null, "temp_mission_path": "<string>"|null}

A malformed or unparseable datagram is dropped and logged at debug level,
never crashes the receive loop -- same defensive posture as
`UnitVelocityReceiver._handle_datagram`.

After a datagram parses, the receiver immediately calls
`collector.mission_file.compute_mission_file_result` on the Hook's two
best-effort paths -- "read it promptly", since the temp copy is
overwritten at the *next* mission start, so the bytes
`GET /mission_start/miz` later serves must be the ones read here, not a
re-open at request time. The result is pushed into a `MissionFileCache`
(served bytes + the current key, for the `409`/`404` logic in
`api.server`'s handler) and folded into the final `MissionStartEvent`
(`mission_key`/`mission_size_bytes`/`mission_file_error`) via
`dataclasses.replace` before that event reaches `MissionStartCache` --
`mission_file.compute_mission_file_result` never raises, including on
decompression-time failures of a malformed/exotic `.miz`, so this can
never turn a wire parse failure into a receive-loop crash.
`serve_forever`'s own per-datagram call is additionally guarded against
any *other* unexpected exception in `_handle_datagram` (belt and braces)
-- this thread is not allowed a single point of permanent failure from
any future unguarded path, mirroring
`audio_sender.AudioPlaybackSender._run`'s worker loop."""

from __future__ import annotations

import dataclasses
import json
import logging
import socket
import time
from types import TracebackType
from typing import Self

from collector.cache import MissionStartCache
from collector.mission_file import MissionFileCache, compute_mission_file_result
from schema import (
    FlightRosterParseError,
    FlightRosterState,
    MissionStartEvent,
    MissionStartParseError,
)

logger = logging.getLogger(__name__)

#: Loopback only, same reasoning as every other channel in this module.
#: A distinct loopback port: `collector.server.DEFAULT_PORT` (7790),
#: `command_sender.DEFAULT_PORT` (7793),
#: `unit_velocity_receiver.DEFAULT_PORT` (7795),
#: `line_of_sight_receiver.DEFAULT_PORT` (7796),
#: `command_sender.LOOK_DIRECTION_DEFAULT_PORT` (7797),
#: `firing_receiver.DEFAULT_PORT` (7798), and this one (7799).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7799

_RECV_BUFFER_SIZE = 4096


class MissionStartReceiver:
    """Accepts mission-start datagrams from the Hook script and pushes
    valid ones into a `MissionStartCache`. Structurally mirrors
    `UnitVelocityReceiver`'s open()/serve_forever()/close() shape."""

    def __init__(
        self,
        cache: MissionStartCache,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
        file_cache: MissionFileCache | None = None,
    ) -> None:
        self._cache = cache
        self._host = host
        self._port = port
        self._socket: socket.socket | None = None
        # Defaults to a fresh, never-populated cache -- same "optional,
        # self-contained" posture as every other optional cache/sender in
        # this codebase (e.g. `api.server.TelemetryAPIServer`'s own
        # constructor defaults) -- keeps every existing
        # `MissionStartReceiver(cache, host=..., port=...)` call site
        # (tests included) working unchanged.
        self._file_cache = file_cache if file_cache is not None else MissionFileCache()

    @property
    def file_cache(self) -> MissionFileCache:
        """The `MissionFileCache` this receiver feeds -- handed to
        `api.server.TelemetryAPIServer` for `GET /mission_start/miz`."""
        return self._file_cache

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
        if self._socket is None:
            raise RuntimeError("call open() before reading port")
        return int(self._socket.getsockname()[1])

    def open(self) -> None:
        """Bind the receive socket. Does not block."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        sock.bind((self._host, self._port))
        self._socket = sock
        logger.info("mission start receiver listening on %s:%d", self._host, self._port)

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def serve_forever(self) -> None:
        """Receive datagrams and push valid ones until `close()` is called
        from another thread -- same shutdown shape as
        `UnitVelocityReceiver.serve_forever`."""
        if self._socket is None:
            raise RuntimeError("call open() before serve_forever()")
        while True:
            try:
                data, _addr = self._socket.recvfrom(_RECV_BUFFER_SIZE)
            except OSError:
                return
            try:
                self._handle_datagram(data)
            except Exception:
                # Defense in depth, independent of `compute_mission_file_
                # result`'s own "never raises" contract: an unexpected
                # exception anywhere in `_handle_datagram` must not end
                # this (daemon) thread permanently -- same posture as
                # `audio_sender.AudioPlaybackSender._run`'s worker loop.
                logger.warning(
                    "unexpected error handling mission start datagram (continuing)",
                    exc_info=True,
                )

    def _handle_datagram(self, data: bytes) -> None:
        try:
            payload = json.loads(data.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            logger.debug(
                "dropping malformed (non-JSON) mission start datagram: %r", data
            )
            return
        if not isinstance(payload, dict):
            logger.debug("dropping non-object mission start datagram: %r", data)
            return
        if "kind" in payload:
            self._handle_roster(payload, data)
            return

        try:
            event = MissionStartEvent.from_dict(
                payload, received_wall_clock_s=time.time()
            )
        except MissionStartParseError:
            logger.debug("dropping malformed mission start datagram: %r", data)
            return

        file_result = compute_mission_file_result(
            event.mission_path, event.temp_mission_path
        )
        self._file_cache.push(file_result)
        event = dataclasses.replace(
            event,
            mission_key=file_result.key,
            mission_size_bytes=file_result.size_bytes,
            mission_file_error=file_result.error,
        )
        if file_result.error is not None:
            logger.info(
                "mission start: sequence=%d mission file error: %s",
                event.sequence,
                file_result.error,
            )

        logger.debug(
            "mission start: sequence=%d theatre=%r mission_key=%r",
            event.sequence,
            event.theatre,
            event.mission_key,
        )
        self._cache.push(event)

    def _handle_roster(self, payload: dict[str, object], data: bytes) -> None:
        """WB-2 `roster`/`stop` messages (`schema.flight_roster`)."""
        try:
            state = FlightRosterState.from_dict(
                payload, received_wall_clock_s=time.time()
            )
        except FlightRosterParseError:
            logger.debug("dropping malformed flight roster datagram: %r", data)
            return
        logger.debug(
            "flight roster: sequence=%d phase=%s members=%d",
            state.sequence,
            state.phase,
            len(state.members),
        )
        self._cache.push_roster(state)
