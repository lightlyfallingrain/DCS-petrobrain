"""Collector-side senders for the inbound command channels.

The collector fires a small JSON command at `Export.lua`'s inbound UDP
listener over loopback, the "collector -> Export.lua" direction.

**`send_command` raises on failure, deliberately:** it drives a real
effector (Petrovich's AI Wheel), and a dropped command is a real
behavioral gap the caller needs to know about, not a state to silently
swallow -- unlike a display-only write, where losing one line is
cosmetic. `send_command` therefore raises `CommandSendError` on a
clearly-failed send (an `OSError` from the underlying socket). Note this
still cannot promise the command *worked* -- UDP is fire-and-forget, so a
`send_command` call that does not raise means only "the datagram was
handed to the OS," never "Petrovich actually searched." Live confirmation
of that is `GET /petrovich_wheel/latest`'s job, not this sender's."""

from __future__ import annotations

import json
import logging
import socket
from types import TracebackType
from typing import Literal, Self

from schema.scenery import SceneryRequest

logger = logging.getLogger(__name__)


def _format_fixed_point(value: float) -> str:
    """Render `value` as fixed-point decimal, never exponent notation --
    `json.dumps` emits exponent form for small magnitudes
    (`json.dumps({'x': 0.00001})` -> `'{"x": 1e-05}'`), which
    `Export.lua`'s `extract_json_number_field` pattern-matches straight
    past the "e" and silently truncates (`"1e-05"` parsed as `1`,
    `"-3.3e-07"` as `-3.3` -- a 60deg-equivalent sight-slew command from
    a near-zero intent). 9 decimal
    places is ample precision for every value on this channel (raw
    `-1.5..1.5` sight/cockpit-switch commands); trailing zeros are
    trimmed but at least one digit after the point is kept so the result
    is still a valid JSON number token (`"0.0"`, never `"0."`)."""
    text = f"{value:.9f}"
    if "." in text:
        text = text.rstrip("0")
        if text.endswith("."):
            text += "0"
    return text


#: Loopback only -- `Export.lua`'s inbound command listener runs inside
#: the same DCS process tree as the collector's UDP peer. A distinct port
#: from `collector.server.DEFAULT_PORT` (Export.lua -> collector, TCP).
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 7793

#: Petrovich search mode -- `"forward"` (`SRCH FWD`, a long wheel-button
#: hold) or `"boresight"` (`SRCH BRST`, a short press). Matches
#: `aircraft_client.AircraftLayerClient.trigger_petrovich_search`'s own
#: `Literal` exactly, the type flowing unchanged from body-layer's tool call
#: through this sender to Export.lua's JSON command.
SearchMode = Literal["forward", "boresight"]


class CommandSendError(RuntimeError):
    """Raised when `CommandSender.send_command` cannot hand its datagram to
    the OS -- see the module docstring for why this sender does not
    swallow that failure."""


class CommandSender:
    """Sends short JSON command datagrams to `Export.lua`'s inbound command
    listener over UDP. Open-once/close-on-shutdown lifecycle, even though
    UDP is connectionless."""

    def __init__(self, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> None:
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

    def open(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def send_command(self, mode: SearchMode) -> None:
        """Send `{"op": "petrovich_search", "mode": mode}` to `Export.lua`'s
        command listener. Raises `CommandSendError` if the underlying socket
        send fails (see the module docstring for why this call does not
        swallow that failure)."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps({"op": "petrovich_search", "mode": mode}).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "petrovich-search command send failed: mode=%r", mode, exc_info=True
            )
            raise CommandSendError(f"failed to send command {mode!r}: {exc}") from exc

    def send_cover_me(self) -> None:
        """Submit the fixed flight-wide Cover Me op to the Export listener."""
        try:
            if self._socket is None:
                self.open()
            sock = self._socket
            assert sock is not None
            sock.sendto(b'{"op":"cover_me"}', (self._host, self._port))
        except OSError as exc:
            logger.warning("cover-me command send failed", exc_info=True)
            raise CommandSendError(f"failed to send cover-me command: {exc}") from exc

    def send_cockpit_switch(self, device: int, cmd: int, value: float) -> None:
        """Send `{"op": "cockpit_switch", "device": device, "cmd": cmd,
        "value": value}` to `Export.lua`'s command listener -- the generic
        cockpit-write channel. Structurally identical to `send_command` above, same
        `CommandSendError` posture (see the module docstring): a dropped
        9K113 switch write is a real behavioral gap, not an opaque display
        string to swallow.

        **No validation happens here** -- same division of labour as
        `LookDirectionSender.send_look_direction`'s own docstring:
        `api.server`'s `POST /command/cockpit_switch` handler validates
        shape (device/cmd integers, value finite) before this method is
        ever called, and `Export.lua`'s own dispatch
        (`handle_cockpit_switch_command`) validates a third time. There is
        **no allow-list of which `(device, cmd)` pairs are accepted** at
        any of those three layers, by user direction; see `aircraft-layer/
        CLAUDE.md`'s "What this is" section.

        `value` is hand-formatted via `_format_fixed_point`, not
        `json.dumps`, so it never reaches `Export.lua` in exponent
        notation (see that helper's docstring)."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = (
            f'{{"op": "cockpit_switch", "device": {device}, "cmd": {cmd}, '
            f'"value": {_format_fixed_point(value)}}}'
        ).encode()
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "cockpit-switch command send failed: device=%r cmd=%r value=%r",
                device,
                cmd,
                value,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send cockpit switch device={device!r} cmd={cmd!r} "
                f"value={value!r}: {exc}"
            ) from exc

    def send_sight_target(
        self,
        goal_az_deg: float,
        goal_el_deg: float,
        goal_rate_az_deg_s: float,
        goal_rate_el_deg_s: float,
        t_sim: float,
    ) -> None:
        """Send `{"op": "sight_target", "goal_az_deg": ..., "goal_el_deg":
        ..., "goal_rate_az_deg_s": ..., "goal_rate_el_deg_s": ...,
        "t_sim": ...}` to `Export.lua`'s command listener -- the 9K113
        pointing channel. A **persistent** world goal, unlike
        `send_cockpit_switch`'s one-shot write: `Export.lua` caches it and
        its own per-frame servo rate-limits a setpoint toward it while
        OBSERV reads on -- hence a narrow op of its own rather than
        `cockpit_switch`'s "write once now" semantics. Same `CommandSendError` posture as `send_cockpit_
        switch`: a dropped goal update is a real behavioral gap, not an
        opaque display string to swallow.

        **No validation happens here** -- same division of labour as
        `send_cockpit_switch`'s own docstring: `api.server`'s `POST
        /command/sight_target` handler validates shape (every value
        finite, in range, including `t_sim`'s own bound) before this
        method is ever called.

        Every field is hand-formatted via `_format_fixed_point`, not
        `json.dumps`, so none ever reaches `Export.lua` in exponent
        notation (see that helper's docstring): body-layer float arithmetic near sight centre
        readily produces values below `1e-4`, exactly the magnitude
        `json.dumps` switches to exponent form for."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = (
            f'{{"op": "sight_target", "goal_az_deg": {_format_fixed_point(goal_az_deg)}, '
            f'"goal_el_deg": {_format_fixed_point(goal_el_deg)}, '
            f'"goal_rate_az_deg_s": {_format_fixed_point(goal_rate_az_deg_s)}, '
            f'"goal_rate_el_deg_s": {_format_fixed_point(goal_rate_el_deg_s)}, '
            f'"t_sim": {_format_fixed_point(t_sim)}}}'
        ).encode()
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "sight-target command send failed: goal_az_deg=%r goal_el_deg=%r "
                "goal_rate_az_deg_s=%r goal_rate_el_deg_s=%r t_sim=%r",
                goal_az_deg,
                goal_el_deg,
                goal_rate_az_deg_s,
                goal_rate_el_deg_s,
                t_sim,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send sight target goal_az_deg={goal_az_deg!r} "
                f"goal_el_deg={goal_el_deg!r} t_sim={t_sim!r}: {exc}"
            ) from exc

    def send_ai_pilot_goal(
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
        """Send `{"op": "ai_pilot_goal", "goal_seq": ..., "param": ...,
        "heading_target_deg": ..., "altitude_target_m": ...,
        "altitude_target_ref": ..., "speed_target_kmh": ...,
        "hvrt_direction": ..., "hvrt_step": ...}` to `Export.lua`'s
        command listener -- mode 2's goal channel, on the same `POST
        /command/*` family. Same `CommandSendError` posture as `send_
        sight_target`/`send_cockpit_switch`: a dropped goal update is a
        real behavioral gap (Lua keeps pressing toward a stale target,
        or stops pressing toward the wrong one), not an opaque display
        string to swallow.

        **Only the fields matching `param` are meaningful** -- `param`
        is a *selector*, not three simultaneous targets (Lua never decides
        which wheel button to press, only what value Petrovich wants held
        right now). `param: None` with every target `None` is the idle/
        all-settled message. `hvrt_direction` travels in the same
        message rather than a separate op.

        **`hvrt_step` is a one-shot trigger, not sticky state** (same
        message, one-shot by construction via `goal_seq` changing on
        every call this layer makes). `Export.lua`'s own `handle_ai_pilot_goal_command` acts on it
        exactly once per distinct `goal_seq` it has not already seen --
        the caller (`body.py`) is responsible for bumping `goal_seq` on
        every call that carries a non-`None` `hvrt_step`, even when
        nothing else in the message changed.

        Plain `json.dumps`, unlike `send_cockpit_switch`/`send_sight_
        target`'s hand-formatted `_format_fixed_point`: every value on
        this channel (a compass heading, a metre altitude, a km/h speed)
        is a real-world magnitude with no near-zero-fraction case, so the
        exponent-notation risk that needs hand-formatting on the 9K113
        channel (small angles/rates near zero) does not apply here --
        same posture as `send_watch_args`/`send_command` below, and
        `json.dumps(None)` is the simplest, correct way to put `null` on
        the wire for the unused fields.

        **No validation happens here** -- same division of labour as
        `send_cockpit_switch`'s own docstring: `api.server`'s `POST
        /command/ai_pilot_goal` handler validates shape before this
        method is ever called, and `Export.lua`'s own dispatch
        (`handle_ai_pilot_goal_command`) checks the same vocabularies and
        bounds again (`AC-B14`).

        `cbtm_action`/`cbtm_seq` are sibling one-shot fields on this same
        message, the same "a pending one-shot trigger travels with the
        ordinary goal message" shape `hvrt_step` above uses. `Export.lua` acts on
        `cbtm_action` exactly once per distinct `cbtm_seq` it has not
        already seen; the caller (`body.py`) bumps `cbtm_seq` on every
        call that carries a new, non-`None` `cbtm_action`.

        `wake` marks this message as a recovery-from-
        align-for-launch goal, so `Export.lua`'s own altitude/speed goal
        ticks know to force a one-step-down-then-back kick when the
        displayed value already matches the target -- a plain settle
        is only correct for an ordinary voice goal."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {
                "op": "ai_pilot_goal",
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
            }
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "ai-pilot-goal command send failed: goal_seq=%r param=%r",
                goal_seq,
                param,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send ai_pilot_goal goal_seq={goal_seq!r} "
                f"param={param!r}: {exc}"
            ) from exc

    def send_flight(
        self,
        epoch: int,
        seq: int,
        until: float,
        kind: str,
        fields: dict[str, object],
    ) -> None:
        """Send `{"op": "flight", "epoch", "seq", "until", "kind", ...
        fields}` to `Export.lua`'s command listener -- the one numbered
        flight channel. Same `CommandSendError` posture
        as `send_ai_pilot_goal`: a dropped handover/goal/set message is
        a real behavioral gap, not an opaque display string to swallow.

        `kind` is one of `"set"`/`"take"`/`"release"` (the mode-2 kinds
        -- `align`/`align_for_launch`/`recover`/`translate`/`hover_hold`/
        `hover_step` -- are refused `wrong_mode` by `Export.lua` itself;
        this layer still accepts sending them, so the API layer's closed
        vocabulary is the whole set). `fields` carries whichever of `heading_
        deg`/`turn`/`turn_rate_deg_s`/`turn_style`/`alt_m`/`alt_ref`/
        `ias_kmh` and the hover part (`hover_h`/`hover_kmh`/`hover_v`/
        `hover_mps`/`hover_stop_m`) this request sets -- flattened straight onto the
        outer JSON object, not nested, since `Export.lua`'s own
        extraction helpers are nesting-blind (every field name on this
        wire is unique).

        **No validation happens here** -- same division of labour as
        every other `send_*` method's own docstring: `api.server`'s
        `POST /command/flight` handler validates shape before this
        method is ever called, and `Export.lua`'s own dispatch
        (`flight_desired.handle_flight_command`) validates a third
        time."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload_dict: dict[str, object] = {
            "op": "flight",
            "epoch": epoch,
            "seq": seq,
            "until": until,
            "kind": kind,
        }
        payload_dict.update(fields)
        payload = json.dumps(payload_dict).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "flight command send failed: seq=%r kind=%r",
                seq,
                kind,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send flight seq={seq!r} kind={kind!r}: {exc}"
            ) from exc

    def send_flight_lease(
        self,
        epoch: int,
        limits: dict[str, float] | None,
        terrain: str | None = None,
    ) -> None:
        """Send `{"op": "flight_lease", "epoch": epoch, "limits": limits,
        "terrain": terrain}` to `Export.lua`'s command listener -- the
        unnumbered flight lease. `Export.lua`'s `flight_control.lua`
        self-arms on a park edge while this lease is fresh; body-layer
        never states the mode. Same `CommandSendError` posture as `send_
        flight_control`: a dropped lease means the next park may not
        self-arm, a real behavioural gap.

        **No `seq` field, same reasoning as `send_reset`** -- this op is
        deliberately unnumbered and sent every poll, never rejected as
        stale.

        `terrain` is the relayed grid string, or `None`/`""` for "nothing to
        relay this poll" -- `Export.lua`'s own regex-based extraction
        reads it by key regardless of where it sits in the JSON object,
        so it travels nested alongside `limits` the same way that field
        does (`extract_json_number_field`/the raw-string extractor scan the whole message text, not a decoded tree).

        **No validation happens here** -- same division of labour as
        every other `send_*` method's own docstring."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {
                "op": "flight_lease",
                "epoch": epoch,
                "limits": limits,
                "terrain": terrain,
            }
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("flight-lease command send failed", exc_info=True)
            raise CommandSendError(f"failed to send flight_lease: {exc}") from exc

    def send_reset(self, epoch: int) -> None:
        """Send `{"op": "reset", "epoch": epoch}` to `Export.lua`'s
        command listener -- body-layer's own process-start reset.
        `commands.lua`'s own `handle_reset_command` dispatches this to
        every seq-carrying channel's own `reset(epoch)` (today:
        `flight_control`/`ai_pilot_wheel`). Same `CommandSendError`
        posture as every other write here: a dropped reset leaves
        Lua's stale command state unreset, and the caller (`belief.
        flight_control`/`body.py`'s own bounded resend loop) needs to
        know that to keep retrying rather than assume it landed.

        **No `seq` field, unlike every other command on this channel**
        -- `epoch` is not a staleness counter (see `Export.lua`'s own
        `handle_reset_command`'s docstring): this op is deliberately
        idempotent and freely re-sendable, which is exactly what the
        caller's own "resend while unconfirmed" loop needs.

        **No validation happens here** -- same division of labour as
        every other `send_*` method's own docstring: `api.server`'s
        `POST /command/reset` handler validates shape before this
        method is ever called."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps({"op": "reset", "epoch": epoch}).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("reset command send failed: epoch=%r", epoch, exc_info=True)
            raise CommandSendError(
                f"failed to send reset epoch={epoch!r}: {exc}"
            ) from exc

    def send_debug(self, payload: dict[str, object]) -> None:
        """Send one debug-API op (`debug_pulse`/`debug_profile`, testing
        aid, `collector.debug_buffer`) to `Export.lua`'s command listener.
        `api.debug_routes` validates the payload first; `Export.lua`'s
        `debug_api.lua` checks it again and ignores it unless its own flag
        file is present. Same `CommandSendError` posture as every other
        write here."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        data = json.dumps(payload).encode("utf-8")
        try:
            sock.sendto(data, (self._host, self._port))
        except OSError as exc:
            logger.warning("debug command send failed: %r", payload, exc_info=True)
            raise CommandSendError(f"failed to send debug op: {exc}") from exc

    def send_watch_args(self, watch_id: str, args: list[int]) -> None:
        """Send `{"op": "watch_args", "watch_id": watch_id, "args": args}`
        to `Export.lua`'s command listener -- the continuous watched-args
        channel. Installs a
        replacement watched set whole, never a merge -- see `Export.lua`'s
        own `handle_watch_args_command`. Same `CommandSendError` posture
        as `send_cockpit_switch`/`send_sight_target`.

        **No validation happens here** -- same division of labour as
        `send_cockpit_switch`'s own docstring: `api.server`'s `POST
        /command/watch_args` handler validates shape (watch_id pattern,
        args non-bool ints in 0..4095, deduped, <= 64) before this method
        is ever called, and `Export.lua`'s own `parse_arg_list` validates
        a third time."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        args_text = ",".join(str(int(a)) for a in args)
        payload = (
            f'{{"op": "watch_args", "watch_id": "{watch_id}", "args": [{args_text}]}}'
        ).encode()
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "watch_args command send failed: watch_id=%r args=%r",
                watch_id,
                args,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send watch_args watch_id={watch_id!r}: {exc}"
            ) from exc

    def send_read_args(self, read_id: str, args: list[int]) -> None:
        """Send `{"op": "read_args", "read_id": read_id, "args": args}` to
        `Export.lua`'s command listener -- the one-shot read channel. The reply does
        not come back on this UDP socket -- it arrives on the existing
        Export.lua<->collector TCP connection
        (`collector.arg_read_broker.ArgReadBroker` is the one caller of
        this method, and is also the one piece of code that waits for that
        reply). Same `CommandSendError` posture as `send_watch_args`."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        args_text = ",".join(str(int(a)) for a in args)
        payload = (
            f'{{"op": "read_args", "read_id": "{read_id}", "args": [{args_text}]}}'
        ).encode()
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "read_args command send failed: read_id=%r args=%r",
                read_id,
                args,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send read_args read_id={read_id!r}: {exc}"
            ) from exc


#: Loopback only -- `petrobrain-line-of-sight-hook.lua`'s own inbound
#: listener runs inside the same DCS process tree as the collector's UDP
#: peer, same reasoning as `DEFAULT_HOST`/`DEFAULT_PORT` above. **Not**
#: `Export.lua`'s command listener (`DEFAULT_PORT` above) -- this directive
#: has to land in the mission-scripting state (`land.*`/`world.*` live
#: there, not in the Export state Export.lua runs in), so it is a
#: Hook-script-owned socket. Loopback ports in use: `collector.server.
#: DEFAULT_PORT` (7790), this module's own `DEFAULT_PORT` (7793),
#: `unit_velocity_receiver.DEFAULT_PORT` (7795),
#: `line_of_sight_receiver.DEFAULT_PORT` (7796), and this one (7797).
LOOK_DIRECTION_DEFAULT_HOST = "127.0.0.1"
LOOK_DIRECTION_DEFAULT_PORT = 7797


class LookDirectionSender:
    """Sends short JSON look-direction command datagrams to the LOS Hook
    script's inbound listener over UDP. Structurally mirrors
    `CommandSender`'s open-once/close-on-shutdown lifecycle and its
    raise-on-failure posture -- a dropped look-direction push is a real
    coverage gap (the cone can go stale), not an opaque display string to
    swallow silently.

    **No validation happens here** -- `api.server`'s `POST /command/
    look_direction` handler validates `hour`/`fov_half_deg` before this
    method is ever called, and the Hook script itself validates and clamps
    a third time (defense in depth). This sender's only job is putting
    already-validated integers on the wire."""

    def __init__(
        self,
        host: str = LOOK_DIRECTION_DEFAULT_HOST,
        port: int = LOOK_DIRECTION_DEFAULT_PORT,
    ) -> None:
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

    def open(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def send_look_direction(self, hour: int, fov_half_deg: int) -> None:
        """Send `{"op": "look_direction", "hour": hour, "fov_half_deg":
        fov_half_deg}` to the LOS Hook script's inbound listener. Raises
        `CommandSendError` if the underlying socket send fails -- see this
        class's own docstring for why this does not swallow that
        failure."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {"op": "look_direction", "hour": hour, "fov_half_deg": fov_half_deg}
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "look-direction command send failed: hour=%r fov_half_deg=%r",
                hour,
                fov_half_deg,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send look direction hour={hour!r} "
                f"fov_half_deg={fov_half_deg!r}: {exc}"
            ) from exc

    def send_probe_points(self, seq: int, points: list[tuple[int, int]]) -> None:
        """Send `{"op": "probe_points", "seq": seq, "points": [[x, z],
        ...]}` to the **same** inbound listener `send_look_direction`
        above targets (the 7797 listener) -- a second op on the same socket, not a
        second channel. No validation here, same division of labour as
        `send_look_direction`'s own docstring: `api.server`'s `POST
        /command/probe_points` handler validates shape/bounds/count before
        this is ever called, and the Hook script clamps a second time.
        Raises `CommandSendError` on send failure, same raise-on-failure
        posture as every write this class already has -- a dropped probe
        push means an open expected-area check silently never resolves,
        which `belief.expected_area`'s own fail-closed contract must be
        able to see rather than guess past."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {"op": "probe_points", "seq": seq, "points": [list(p) for p in points]}
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "probe-points command send failed: seq=%r points=%r",
                seq,
                points,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send probe points seq={seq!r} points={points!r}: {exc}"
            ) from exc

    def send_gather(self, seq: int, runs: list[tuple[int, int, int]]) -> None:
        """Send `{"op": "gather", "seq": seq, "runs": [[ix, iz0, n], ...]}`
        to the same inbound listener as the ops above (WM-M12). The API
        validates first (`schema.gather.validate_gather_request`) and the
        Hook checks again. Raises `CommandSendError` on send failure."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {"op": "gather", "seq": seq, "runs": [list(r) for r in runs]}
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("gather command send failed: seq=%r", seq, exc_info=True)
            raise CommandSendError(f"failed to send gather seq={seq!r}: {exc}") from exc

    def send_roads(self, seq: int, runs: list[tuple[int, int, int]]) -> None:
        """Send `{"op": "roads", "seq", "runs"}` to the same inbound listener
        (WM-M15); the runs are `gather`'s, validated the same way first.
        Raises `CommandSendError` on send failure."""
        self._send_op("roads", seq, {"runs": [list(r) for r in runs]})

    def send_airbases(self, seq: int) -> None:
        """Send `{"op": "airbases", "seq"}` to the same inbound listener
        (WM-M15). Raises `CommandSendError` on send failure."""
        self._send_op("airbases", seq, {})

    def _send_op(self, op: str, seq: int, fields: dict[str, object]) -> None:
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it
        payload = json.dumps({"op": op, "seq": seq, **fields}).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("%s command send failed: seq=%r", op, seq, exc_info=True)
            raise CommandSendError(f"failed to send {op} seq={seq!r}: {exc}") from exc

    def send_scenery(self, request: SceneryRequest) -> None:
        """Send `{"op": "scenery", "seq", "x0", "y0", "z0", "x1", "y1", "z1"}` to the same
        inbound listener (WM-M14). The API validates first
        (`schema.scenery.validate_scenery_request`) and the Hook checks
        again. Raises `CommandSendError` on send failure."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {
                "op": "scenery",
                "seq": request.seq,
                "x0": request.x0,
                "y0": request.y0,
                "z0": request.z0,
                "x1": request.x1,
                "y1": request.y1,
                "z1": request.z1,
            }
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "scenery command send failed: seq=%r", request.seq, exc_info=True
            )
            raise CommandSendError(
                f"failed to send scenery seq={request.seq!r}: {exc}"
            ) from exc

    def send_terrain_points(self, seq: int, points: list[tuple[int, int]]) -> None:
        """Send `{"op": "terrain_points", "seq": seq, "points": [[x, z],
        ...]}` to the **same** inbound listener `send_look_direction`/
        `send_probe_points` above target -- a third op on the same socket, not a third
        channel. No validation here, same division of labour as every
        other `send_*` method: `api.server`'s `POST /command/
        terrain_points` handler validates shape/bounds/count before
        this is ever called, and the Hook script clamps a second time.
        Raises `CommandSendError` on send failure, same raise-on-failure
        posture as every write this class already has -- a dropped
        terrain push means the look-ahead loses one poll's worth of
        fresh grid, which the law's own `terrain_max_age_s` already
        degrades gracefully from (never a crash, never a stale-guessed
        height)."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it

        payload = json.dumps(
            {"op": "terrain_points", "seq": seq, "points": [list(p) for p in points]}
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning(
                "terrain-points command send failed: seq=%r points=%r",
                seq,
                points,
                exc_info=True,
            )
            raise CommandSendError(
                f"failed to send terrain points seq={seq!r} points={points!r}: {exc}"
            ) from exc

    def send_wingman_sightlines(self, request_id: int, rays: list[list[float]]) -> None:
        """Send a validated batch on the existing LOS command socket."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None
        payload = json.dumps(
            {"op": "wingman_sightlines", "request_id": request_id, "rays": rays}
        ).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            raise CommandSendError(f"failed to send wingman sightlines: {exc}") from exc


#: WB-3 wingman commands go to `petrobrain-mission-start-hook.lua`'s own
#: listener (it holds the mission sequence and the flight's unit table).
#: Loopback only, a distinct port from every other Hook listener above.
WINGMAN_DEFAULT_HOST = "127.0.0.1"
WINGMAN_DEFAULT_PORT = 7807


class WingmanSender:
    """Sends wingman goals (`schema.wingman_command`) to the mission-start
    Hook's listener over UDP. Same open-once lifecycle and raise-on-failure
    posture as `LookDirectionSender`; `api.server` checks every command
    before it gets here, and the Hook checks and clamps again."""

    def __init__(
        self, host: str = WINGMAN_DEFAULT_HOST, port: int = WINGMAN_DEFAULT_PORT
    ) -> None:
        self._host = host
        self._port = port
        self._socket: socket.socket | None = None

    def open(self) -> None:
        self._socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def close(self) -> None:
        if self._socket is not None:
            self._socket.close()
            self._socket = None

    def send_wingman(self, command: dict[str, object]) -> None:
        """Send `command` with `"op": "wingman"` added. Raises
        `CommandSendError` if the socket send fails."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it
        payload = json.dumps({"op": "wingman", **command}).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("wingman command send failed: %r", command, exc_info=True)
            raise CommandSendError(f"failed to send wingman command: {exc}") from exc

    def send_message(self, text: str) -> None:
        """Send `{"op": "message", "text": text}` (BL-B182,
        `schema.screen_message`) to the same Hook listener. Raises
        `CommandSendError` if the socket send fails."""
        if self._socket is None:
            self.open()
        sock = self._socket
        assert sock is not None  # `open()` above always sets it
        payload = json.dumps({"op": "message", "text": text}).encode("utf-8")
        try:
            sock.sendto(payload, (self._host, self._port))
        except OSError as exc:
            logger.warning("screen message send failed: %r", text, exc_info=True)
            raise CommandSendError(f"failed to send screen message: {exc}") from exc
