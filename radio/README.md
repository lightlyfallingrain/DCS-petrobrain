# Simulated intra-flight radio

Deploy the updated `Export.lua` and the complete `Petrobrain/` Lua bundle
on the Windows DCS machine before using the radio. Check that the collector
logs a matching Export version when DCS connects.
[Aircraft-layer deployment instructions](../aircraft-layer/WORKFLOW.md#deploy-exportlua-windows-box-once-per-change)

Run from the `radio/` directory after creating its `.venv`.

```sh
PYTHONPATH=src .venv/bin/python -m flight_radio \
  --aircraft-layer-url http://localhost:7791 \
  --audio-adapter-url http://localhost:7795
```

The service defaults to loopback port 7808. Configure body-layer with
`--radio-url http://localhost:7808` and point `--mission-interpreter-url` at
the running Mission Interpreter. Once Mission Interpreter reads the active
mission, wingmen join its Mi-24 R-863 channel 0 frequency. The player starts
with that preset while the Export session awaits its first cockpit radio
sample. Afterwards, the selected and powered R-863 or R-828 in Radio mode
sets the player's frequency. ICS, unsupported sources, and disconnected
telemetry clear it. Select R-863 channel 0 and say “Flight” to check in.

Radio queues speech for the player's tuned and audible receive path.
Aircraft-layer checks the frequency and applies current cockpit volume at
playback. Lowering receive volume to zero still allows transmission. A
wingman that receives a mark stores its spoken grid even when the player
cannot hear the call.

The run script and launcher use the aircraft-layer and audio-adapter
addresses from the existing environment file. For launcher setup, set
`OPT_BODY_LAYER_RADIO_URL` in `petrobrain.env`, then enable the body-layer
radio URL option.

On the current frequency, say “Flight, set radio channel three R eight six
three” or address one wingman by number. For Mi-24 wingmen, “Flight, set
radio channel three” defaults to R-863. Each wingman finishes its readback
on the old frequency before looking up the current mission’s preset and
switching. When channel data is unavailable, the wingman says
“petrobrain error - no radio channel data” and stays on the old frequency.
Tune the cockpit to the destination and say “Flight” to check in.

Say “say again” over radio to hear the latest full message on the selected
frequency from its original sender. Say “Three, say again” or use an
individual callsign to hear that wingman’s latest full message. Callsign-only replies and check-ins leave
the last full message eligible. The sender must still be on that frequency.

Run audio-adapter with `--target aircraft-layer` for simulated radio.
For direct runs, configure playback completion events on the path back
to body-layer.

1. Set the aircraft-layer collector’s `--playback-events-url` to
   `http://<audio-adapter-host>:7795/playback/events` using the adapter’s
   reachable address and port.
2. Set audio-adapter’s `--body-layer-url` to the body-layer event listener’s
   base URL, typically `http://<body-layer-host>:7806`.
3. Set body-layer’s `--audio-events-host` to a listener address reachable
   from audio-adapter. Its `--audio-events-port` defaults to 7806.

The reply gap starts at playback completion when the player can hear the
line. A wingman can acknowledge and switch channels without local playback.
An accepted readback with no terminal event settles at the playback timeout.

Use `GET /state` to see registered wingmen and the player's current frequency.
Set `--transmission-log` to append
frequencies, speech, data and recipients to a JSONL file. Each transmission
also appears on stdout with its sequence number, sender and speech text,
including transmissions without recipients.
