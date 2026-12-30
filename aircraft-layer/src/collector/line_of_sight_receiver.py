"""Collector-side receiver for the DCS-driven line-of-sight channel.

Structurally mirrors `unit_velocity_receiver.UnitVelocityReceiver`:
`petrobrain-line-of-sight-hook.lua` sends one UDP datagram per
poll (1 Hz) to this receiver over loopback, carrying the whole poll's
line-of-sight snapshot. Same open()/serve_forever()/close() lifecycle, run
on its own background thread (`collector/__main__.py`).

Wire format, one JSON object per datagram (matches `schema.line_of_sight.
LineOfSightSnapshot.from_wire`):

    {"payload": "<units_in_bubble>|<units_in_wedge>|<sightlines_computed>|"
                "<hour_used>|<fov_half_deg_used>|<t_sim>|<entries>",
     "bridge_call_ms": <float>}

A malformed or unparseable datagram is dropped and logged at debug level,
never crashes the receive loop -- same defensive posture as
`UnitVelocityReceiver._handle_datagram`."""

from __future__ import annotations

import json
import logging
import socket
import time
from types import TracebackType
from typing import Self

from collector.cache import LineOfSightCache
from schema.gather import GatherAnswer, GatherParseError
from schema.line_of_sight import LineOfSightParseError, LineOfSightSnapshot
from schema.roads_airbases import (
    AirbasesAnswer,
    AirbasesParseError,
    RoadsAnswer,
    RoadsParseError,
)
from schema.scenery import SceneryAnswer, SceneryParseError

logger = logging.getLogger(__name__)

#: Loopback only, same reasoning as every other channel in this module. A
#: distinct loopback port: `collector.server.DEFAULT_PORT` (7790),
#: `command_sender.DEFAULT_PORT` (7793),
#: `unit_velocity_receiver.DEFAULT_PORT` (7795), and this one (7796).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7796

_RECV_BUFFER_SIZE = 65536


class LineOfSightReceiver:
    """Accepts line-of-sight snapshot datagrams from the LOS Hook script
    and pushes valid ones into a `LineOfSightCache`. Structurally mirrors
    `UnitVelocityReceiver`'s open()/serve_forever()/close() shape."""

    def __init__(
        self,
        cache: LineOfSightCache,
        host: str = DEFAULT_HOST,
        port: int = DEFAULT_PORT,
    ) -> None:
        self._cache = cache
        self._host = host
        self._port = port
        self._socket: socket.socket | None = None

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
        logger.info("line of sight receiver listening on %s:%d", self._host, self._port)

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
            self._handle_datagram(data)

    def _handle_datagram(self, data: bytes) -> None:
        try:
            envelope = json.loads(data.decode("utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError):
            logger.debug(
                "dropping malformed (non-JSON) line of sight datagram: %r", data
            )
            return
        if not isinstance(envelope, dict):
            logger.debug("dropping non-object line of sight datagram: %r", data)
            return

        gather_raw = envelope.get("gather")
        if gather_raw is not None:
            self._handle_gather(gather_raw, envelope.get("bridge_call_ms"))
            return
        scenery_raw = envelope.get("scenery")
        if scenery_raw is not None:
            self._handle_scenery(scenery_raw, envelope.get("bridge_call_ms"))
            return
        roads_raw = envelope.get("roads")
        if roads_raw is not None:
            self._handle_roads(roads_raw, envelope.get("bridge_call_ms"))
            return
        airbases_raw = envelope.get("airbases")
        if airbases_raw is not None:
            self._handle_airbases(airbases_raw, envelope.get("bridge_call_ms"))
            return

        payload = envelope.get("payload")
        bridge_call_ms = envelope.get("bridge_call_ms")
        if not isinstance(payload, str) or isinstance(bridge_call_ms, bool):
            logger.debug("dropping malformed line of sight envelope: %r", envelope)
            return
        if not isinstance(bridge_call_ms, int | float):
            logger.debug("dropping malformed line of sight envelope: %r", envelope)
            return

        # The probe answer rides as its own optional envelope key, never
        # inside `payload`. Absent (older Hook) or not-a-string both mean
        # "no probe answers this poll"; a malformed-but-present string is
        # dropped on its own (below), not folded into the payload-parse
        # failure above.
        probes_raw = envelope.get("probes")
        if not isinstance(probes_raw, str):
            probes_raw = None

        # Same optional-envelope-key posture as `probes_raw` above.
        terrain_raw = envelope.get("terrain")
        if not isinstance(terrain_raw, str):
            terrain_raw = None

        sightlines = envelope.get("wingman_sightlines")
        try:
            snapshot = LineOfSightSnapshot.from_wire(
                payload,
                bridge_call_ms=float(bridge_call_ms),
                received_wall_clock_s=time.time(),
                probes_raw=probes_raw,
                terrain_raw=terrain_raw,
                wingman_sightlines_raw=sightlines
                if isinstance(sightlines, str)
                else None,
            )
        except LineOfSightParseError:
            logger.debug("dropping malformed line of sight payload: %r", payload)
            return

        logger.debug(
            "line of sight snapshot: units_in_bubble=%d units_in_wedge=%d "
            "sightlines_computed=%d bridge_call_ms=%.2f",
            snapshot.units_in_bubble,
            snapshot.units_in_wedge,
            snapshot.sightlines_computed,
            snapshot.bridge_call_ms,
        )
        self._cache.push(snapshot)

    def _handle_gather(self, raw: object, bridge_call_ms: object) -> None:
        """A `gather` answer is its own datagram (no LOS payload); a
        malformed one is dropped whole."""
        if (
            not isinstance(raw, str)
            or isinstance(bridge_call_ms, bool)
            or not isinstance(bridge_call_ms, int | float)
        ):
            logger.debug("dropping malformed gather envelope")
            return
        try:
            answer = GatherAnswer.from_wire(
                raw,
                bridge_call_ms=float(bridge_call_ms),
                received_wall_clock_s=time.time(),
            )
        except GatherParseError:
            logger.debug("dropping malformed gather answer: %r", raw[:80])
            return
        self._cache.push_gather(answer)

    def _handle_scenery(self, raw: object, bridge_call_ms: object) -> None:
        """A `scenery` answer is its own datagram, like `gather`'s; a
        malformed one is dropped whole."""
        if (
            not isinstance(raw, str)
            or isinstance(bridge_call_ms, bool)
            or not isinstance(bridge_call_ms, int | float)
        ):
            logger.debug("dropping malformed scenery envelope")
            return
        try:
            answer = SceneryAnswer.from_wire(
                raw,
                bridge_call_ms=float(bridge_call_ms),
                received_wall_clock_s=time.time(),
            )
        except SceneryParseError:
            logger.debug("dropping malformed scenery answer: %r", raw[:80])
            return
        self._cache.push_scenery(answer)

    def _handle_roads(self, raw: object, bridge_call_ms: object) -> None:
        """A `roads` answer is its own datagram (WM-M15); a malformed one is
        dropped whole."""
        if not _answer_envelope_ok(raw, bridge_call_ms):
            logger.debug("dropping malformed roads envelope")
            return
        assert isinstance(raw, str) and isinstance(bridge_call_ms, int | float)
        try:
            answer = RoadsAnswer.from_wire(
                raw,
                bridge_call_ms=float(bridge_call_ms),
                received_wall_clock_s=time.time(),
            )
        except RoadsParseError:
            logger.debug("dropping malformed roads answer: %r", raw[:80])
            return
        self._cache.push_roads(answer)

    def _handle_airbases(self, raw: object, bridge_call_ms: object) -> None:
        """An `airbases` answer is its own datagram (WM-M15); a malformed
        one is dropped whole."""
        if not _answer_envelope_ok(raw, bridge_call_ms):
            logger.debug("dropping malformed airbases envelope")
            return
        assert isinstance(raw, str) and isinstance(bridge_call_ms, int | float)
        try:
            answer = AirbasesAnswer.from_wire(
                raw,
                bridge_call_ms=float(bridge_call_ms),
                received_wall_clock_s=time.time(),
            )
        except AirbasesParseError:
            logger.debug("dropping malformed airbases answer: %r", raw[:80])
            return
        self._cache.push_airbases(answer)


def _answer_envelope_ok(raw: object, bridge_call_ms: object) -> bool:
    return (
        isinstance(raw, str)
        and not isinstance(bridge_call_ms, bool)
        and isinstance(bridge_call_ms, int | float)
    )
