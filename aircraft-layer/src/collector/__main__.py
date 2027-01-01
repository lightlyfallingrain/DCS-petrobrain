"""Run the collector process: Export.lua listener + Mac-facing LAN API.

Both `CollectorServer` (loopback push from Export.lua) and `TelemetryAPIServer`
(LAN-reachable poll API) run in this one process, sharing the caches.
`--dump-interval` prints the latest sample to stdout, for watching the
pipeline without a separate HTTP client.

Write paths (collector -> DCS or this box), each handed to
`TelemetryAPIServer`:

- `CommandSender` -- `Export.lua`'s inbound UDP listener (`POST
  /command/*`, also the install side of watched args).
- `AudioPlaybackSender` -- `POST /audio/play`; plays audio directly on this
  box via `winsound`, no loopback peer. Its gate/volume provider is
  `Spu8Cache.gate_state`. With `--playback-events-url`, each line's end
  goes to audio-adapter through `PlaybackEventSender`.
- With `--body-events-url`, cockpit events (`collector.cockpit_events`)
  go to body-layer through a `JsonEventSender`.
- `LookDirectionSender` -- the LOS Hook script's own inbound listener
  (`land.*`/`world.*` are only reachable from the mission-scripting state,
  not Export's).

Hook -> collector receivers, each opened and run on its own background
thread:

- `UnitVelocityReceiver` -> `UnitVelocityCache` (`GET /unit_velocity/latest`).
- `LineOfSightReceiver` -> `LineOfSightCache` (`GET /line_of_sight/latest`).
- `FiringEventsReceiver` -> `EmitterTracker` (`GET /firing/latest`): not a
  `*Cache` but a small stateful machine that latches/watchdogs raw
  `S_EVENT_SHOOTING_START`/`_END` events into "who is currently firing" --
  see that module's own docstring.
- `MissionStartReceiver` -> `MissionStartCache` (`GET
  /mission_start/latest`), plus its own `file_cache` (a `MissionFileCache`,
  constructed inside the receiver) holding the current event's temp-copy
  bytes + reuse key, served by `GET /mission_start/miz`.

Export.lua-fed caches (via `CollectorServer`): telemetry, world objects,
Petrovich indication/wheel, PTT, SPU-8 (`/spu8/state`, also gating
Mi-24P intercom), sight servo, payload, AI-pilot wheel,
flight control, flight desired, and `WatchedArgsCache`.

`ArgReadBroker` is different in kind from every cache: it is not fed by
`CollectorServer` passively, it *drives* a UDP send (via `command_sender`)
and then blocks the calling `POST /query/read_args` HTTP handler thread
until `CollectorServer`'s own connection thread calls `handle_reply_line`
on the matching "read_id" TCP reply -- so the one instance is shared
between the collector and API server.

Usage: python -m collector [--host HOST] [--port PORT] [--api-host HOST]
       [--api-port PORT]
       [--command-host HOST] [--command-port PORT]
       [--unit-velocity-host HOST] [--unit-velocity-port PORT]
       [--mission-start-host HOST] [--mission-start-port PORT]
       [--dump-interval SECONDS] [--debug]
"""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from pathlib import Path

from api.server import DEFAULT_HOST as API_DEFAULT_HOST
from api.server import DEFAULT_PORT as API_DEFAULT_PORT
from api.server import TelemetryAPIServer
from collector.arg_read_broker import ArgReadBroker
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
    intercom_gate_state,
)
from collector.command_sender import DEFAULT_HOST as COMMAND_DEFAULT_HOST
from collector.command_sender import DEFAULT_PORT as COMMAND_DEFAULT_PORT
from collector.command_sender import (
    LOOK_DIRECTION_DEFAULT_HOST,
    LOOK_DIRECTION_DEFAULT_PORT,
    WINGMAN_DEFAULT_HOST,
    WINGMAN_DEFAULT_PORT,
    CommandSender,
    LookDirectionSender,
    WingmanSender,
)
from collector.debug_buffer import DebugBuffer
from collector.firing_receiver import DEFAULT_HOST as FIRING_DEFAULT_HOST
from collector.firing_receiver import DEFAULT_PORT as FIRING_DEFAULT_PORT
from collector.firing_receiver import EmitterTracker, FiringEventsReceiver
from collector.gazelle_ptt import GazellePoller
from collector.gazelle_windows import windows_gazelle_input, windows_saved_games
from collector.json_event_sender import JsonEventSender
from collector.line_of_sight_receiver import DEFAULT_HOST as LOS_DEFAULT_HOST
from collector.line_of_sight_receiver import DEFAULT_PORT as LOS_DEFAULT_PORT
from collector.line_of_sight_receiver import LineOfSightReceiver
from collector.mission_start_receiver import (
    DEFAULT_HOST as MISSION_START_DEFAULT_HOST,
)
from collector.mission_start_receiver import (
    DEFAULT_PORT as MISSION_START_DEFAULT_PORT,
)
from collector.mission_start_receiver import MissionStartReceiver
from collector.playback_events import PlaybackEventSender
from collector.radio_cache import RadioCache
from collector.server import DEFAULT_HOST, DEFAULT_PORT, CollectorServer
from collector.unit_velocity_receiver import DEFAULT_HOST as UNIT_VELOCITY_DEFAULT_HOST
from collector.unit_velocity_receiver import DEFAULT_PORT as UNIT_VELOCITY_DEFAULT_PORT
from collector.unit_velocity_receiver import UnitVelocityReceiver


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", default=DEFAULT_HOST, help="Export.lua listener host (loopback)"
    )
    parser.add_argument(
        "--port", type=int, default=DEFAULT_PORT, help="Export.lua listener port"
    )
    parser.add_argument(
        "--api-host", default=API_DEFAULT_HOST, help="Mac-facing LAN API host"
    )
    parser.add_argument(
        "--api-port", type=int, default=API_DEFAULT_PORT, help="Mac-facing LAN API port"
    )
    parser.add_argument(
        "--command-host",
        default=COMMAND_DEFAULT_HOST,
        help="Export.lua's inbound command listener host (loopback)",
    )
    parser.add_argument(
        "--command-port",
        type=int,
        default=COMMAND_DEFAULT_PORT,
        help="Export.lua's inbound command listener port",
    )
    parser.add_argument(
        "--unit-velocity-host",
        default=UNIT_VELOCITY_DEFAULT_HOST,
        help="mission-telemetry Hook script's UDP sender host (loopback)",
    )
    parser.add_argument(
        "--unit-velocity-port",
        type=int,
        default=UNIT_VELOCITY_DEFAULT_PORT,
        help="mission-telemetry Hook script's UDP sender port",
    )
    parser.add_argument(
        "--line-of-sight-host",
        default=LOS_DEFAULT_HOST,
        help="line-of-sight Hook script's UDP sender host (loopback)",
    )
    parser.add_argument(
        "--line-of-sight-port",
        type=int,
        default=LOS_DEFAULT_PORT,
        help="line-of-sight Hook script's UDP sender port",
    )
    parser.add_argument(
        "--look-direction-host",
        default=LOOK_DIRECTION_DEFAULT_HOST,
        help="line-of-sight Hook script's inbound command listener host (loopback)",
    )
    parser.add_argument(
        "--look-direction-port",
        type=int,
        default=LOOK_DIRECTION_DEFAULT_PORT,
        help="line-of-sight Hook script's inbound command listener port",
    )
    parser.add_argument(
        "--wingman-host",
        default=WINGMAN_DEFAULT_HOST,
        help="mission-start Hook script's inbound wingman listener host (loopback)",
    )
    parser.add_argument(
        "--wingman-port",
        type=int,
        default=WINGMAN_DEFAULT_PORT,
        help="mission-start Hook script's inbound wingman listener port",
    )
    parser.add_argument(
        "--mission-start-host",
        default=MISSION_START_DEFAULT_HOST,
        help="mission-start Hook script's UDP sender host (loopback)",
    )
    parser.add_argument(
        "--mission-start-port",
        type=int,
        default=MISSION_START_DEFAULT_PORT,
        help="mission-start Hook script's UDP sender port",
    )
    parser.add_argument(
        "--firing-host",
        default=FIRING_DEFAULT_HOST,
        help="firing-events Hook script's UDP sender host (loopback)",
    )
    parser.add_argument(
        "--firing-port",
        type=int,
        default=FIRING_DEFAULT_PORT,
        help="firing-events Hook script's UDP sender port",
    )
    parser.add_argument(
        "--dump-interval",
        type=float,
        default=1.0,
        help="seconds between stdout dumps of the latest sample",
    )
    parser.add_argument(
        "--playback-events-url",
        default=None,
        help=(
            "audio-adapter's POST /playback/events URL; report when each "
            "spoken line ends (off when absent)"
        ),
    )
    parser.add_argument(
        "--body-events-url",
        default=None,
        help=(
            "body-layer's POST /aircraft/events URL; push cockpit events such "
            "as launch_authorized (off when absent)"
        ),
    )
    parser.add_argument(
        "--dcs-install",
        type=Path,
        default=None,
        help=(
            "DCS World install folder, read-only: serves each theatre's "
            "towns.lua and beacons.lua to world-model (GET /dcs_files/...); "
            "off when absent"
        ),
    )
    parser.add_argument(
        "--dcs-saved-games",
        type=Path,
        help="override the active DCS Saved Games profile root for Gazelle joystick PTT",
    )
    parser.add_argument(
        "--debug-api",
        action="store_true",
        help=(
            "testing aid: serve /debug/trace, /debug/acks, /debug/pulse and "
            "/debug/profile (Export.lua needs Scripts\\aircraft_layer_debug_api.flag)"
        ),
    )
    parser.add_argument(
        "--debug",
        action="store_true",
        help="log every received line and parse result (DEBUG level)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
    )
    logger = logging.getLogger(__name__)

    cache = TelemetryCache()
    world_objects_cache = WorldObjectsCache()
    petrovich_indication_cache = PetrovichIndicationCache()
    petrovich_wheel_cache = PetrovichWheelCache()
    command_sender = CommandSender(host=args.command_host, port=args.command_port)
    command_sender.open()
    unit_velocity_cache = UnitVelocityCache()
    unit_velocity_receiver = UnitVelocityReceiver(
        unit_velocity_cache, host=args.unit_velocity_host, port=args.unit_velocity_port
    )
    unit_velocity_receiver.open()
    unit_velocity_receiver_thread = threading.Thread(
        target=unit_velocity_receiver.serve_forever, daemon=True
    )
    unit_velocity_receiver_thread.start()
    line_of_sight_cache = LineOfSightCache()
    line_of_sight_receiver = LineOfSightReceiver(
        line_of_sight_cache,
        host=args.line_of_sight_host,
        port=args.line_of_sight_port,
    )
    line_of_sight_receiver.open()
    line_of_sight_receiver_thread = threading.Thread(
        target=line_of_sight_receiver.serve_forever, daemon=True
    )
    line_of_sight_receiver_thread.start()
    mission_start_cache = MissionStartCache()
    mission_start_receiver = MissionStartReceiver(
        mission_start_cache,
        host=args.mission_start_host,
        port=args.mission_start_port,
        recovery_address=(args.wingman_host, args.wingman_port),
    )
    mission_start_receiver.open()
    mission_start_receiver_thread = threading.Thread(
        target=mission_start_receiver.serve_forever, daemon=True
    )
    mission_start_receiver_thread.start()
    look_direction_sender = LookDirectionSender(
        host=args.look_direction_host, port=args.look_direction_port
    )
    look_direction_sender.open()
    wingman_sender = WingmanSender(host=args.wingman_host, port=args.wingman_port)
    wingman_sender.open()
    emitter_tracker = EmitterTracker()
    firing_events_receiver = FiringEventsReceiver(
        emitter_tracker, host=args.firing_host, port=args.firing_port
    )
    firing_events_receiver.open()
    firing_events_receiver_thread = threading.Thread(
        target=firing_events_receiver.serve_forever, daemon=True
    )
    firing_events_receiver_thread.start()

    # One cache, handed to both halves: the collector fills it from
    # Export.lua's ptt lines and the API serves it to the capture process.
    ptt_cache = PttCache()
    gazelle_poller = None
    if sys.platform == "win32":
        try:
            gazelle_poller = GazellePoller(
                ptt_cache.gazelle,
                windows_gazelle_input(),
                windows_saved_games,
                args.dcs_saved_games,
            )
        except (OSError, AttributeError):
            logger.warning("Windows Gazelle joystick PTT unavailable", exc_info=True)
        else:
            gazelle_poller.open()

    spu8_cache = Spu8Cache()
    radio_cache = RadioCache()
    playback_events: PlaybackEventSender | None = None
    if args.playback_events_url is not None:
        playback_events = PlaybackEventSender(args.playback_events_url)
        playback_events.open()
    audio_sender = AudioPlaybackSender(
        gate_state=lambda: intercom_gate_state(ptt_cache.latest(), spu8_cache),
        radio_gate_state=lambda hz: radio_cache.gate_state(hz, ptt_cache.latest()),
        on_event=playback_events.emit if playback_events is not None else None,
    )
    audio_sender.open()

    # Reuses command_sender (above) for the install side
    # (POST /command/watch_args); the one-shot read side
    # (POST /query/read_args) is arg_read_broker below, which also drives
    # command_sender directly (its own send_read_args).
    watched_args_cache = WatchedArgsCache()
    arg_read_broker = ArgReadBroker(command_sender)
    # The DCS-slave servo's own status feed, separate from
    # watched_args_cache above (see `schema.sight_servo`).
    sight_servo_cache = SightServoCache()
    # The ownship loadout feed, same "latest of one, fed on change" shape
    # as every cache above.
    payload_cache = PayloadCache()
    # The AI-pilot-wheel status feed, a per-frame "latest of one" like
    # sight_servo_cache above.
    ai_pilot_wheel_cache = AiPilotWheelCache()
    # The mode-1 flight-control status feed, per-frame "latest of one".
    flight_control_cache = FlightControlCache()
    # The flight-desired status feed, per-frame "latest of one".
    flight_desired_cache = FlightDesiredCache()

    debug_buffer = DebugBuffer() if args.debug_api else None
    if args.dcs_install is not None and not (args.dcs_install / "Mods").is_dir():
        logger.warning(
            "--dcs-install %s has no Mods folder; towns.lua and beacons.lua will not be served",
            args.dcs_install,
        )
    if debug_buffer is not None:
        logger.info(
            "debug API on: /debug/trace, /debug/acks, /debug/pulse, /debug/profile"
        )
    body_events: JsonEventSender | None = None
    if args.body_events_url is not None:
        body_events = JsonEventSender(args.body_events_url, "body event")
        body_events.open()
    collector = CollectorServer(
        cache,
        world_objects_cache,
        petrovich_indication_cache,
        petrovich_wheel_cache,
        ptt_cache=ptt_cache,
        radio_cache=radio_cache,
        spu8_cache=spu8_cache,
        sight_servo_cache=sight_servo_cache,
        watched_args_cache=watched_args_cache,
        arg_read_broker=arg_read_broker,
        payload_cache=payload_cache,
        ai_pilot_wheel_cache=ai_pilot_wheel_cache,
        flight_control_cache=flight_control_cache,
        flight_desired_cache=flight_desired_cache,
        debug_buffer=debug_buffer,
        on_cockpit_event=body_events.send if body_events is not None else None,
        host=args.host,
        port=args.port,
    )
    collector.open()
    collector_thread = threading.Thread(target=collector.serve_forever, daemon=True)
    collector_thread.start()

    api = TelemetryAPIServer(
        cache,
        world_objects_cache,
        host=args.api_host,
        port=args.api_port,
        petrovich_indication_cache=petrovich_indication_cache,
        petrovich_wheel_cache=petrovich_wheel_cache,
        command_sender=command_sender,
        audio_sender=audio_sender,
        radio_cache=radio_cache,
        unit_velocity_cache=unit_velocity_cache,
        ptt_cache=ptt_cache,
        spu8_cache=spu8_cache,
        line_of_sight_cache=line_of_sight_cache,
        look_direction_sender=look_direction_sender,
        emitter_tracker=emitter_tracker,
        mission_start_cache=mission_start_cache,
        mission_file_cache=mission_start_receiver.file_cache,
        watched_args_cache=watched_args_cache,
        sight_servo_cache=sight_servo_cache,
        arg_read_broker=arg_read_broker,
        payload_cache=payload_cache,
        ai_pilot_wheel_cache=ai_pilot_wheel_cache,
        flight_control_cache=flight_control_cache,
        flight_desired_cache=flight_desired_cache,
        debug_buffer=debug_buffer,
        wingman_sender=wingman_sender,
        dcs_install=args.dcs_install,
    )
    api.open()
    api_thread = threading.Thread(target=api.serve_forever, daemon=True)
    api_thread.start()

    try:
        while True:
            time.sleep(args.dump_interval)
            sample = cache.latest()
            logger.debug(sample if sample is not None else "(no sample received yet)")
    except KeyboardInterrupt:
        pass
    finally:
        api.close()
        collector.close()
        if gazelle_poller is not None:
            gazelle_poller.close()
        command_sender.close()
        audio_sender.close()
        if playback_events is not None:
            playback_events.close()
        if body_events is not None:
            body_events.close()
        unit_velocity_receiver.close()
        line_of_sight_receiver.close()
        look_direction_sender.close()
        wingman_sender.close()
        firing_events_receiver.close()
        mission_start_receiver.close()


if __name__ == "__main__":
    main()
