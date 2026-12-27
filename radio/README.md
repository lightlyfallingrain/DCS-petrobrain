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
`--radio-url http://localhost:7808 --wingman-frequency-hz <Hz>`. Choose an
available cockpit preset with that frequency for the Mi-24. The run script
and launcher use the aircraft-layer and audio-adapter addresses from the
existing environment file.

For launcher setup, set `OPT_BODY_LAYER_RADIO_URL` and
`OPT_BODY_LAYER_WINGMAN_FREQUENCY_HZ` in `petrobrain.env`, then enable
both body-layer options in the launcher.

Use `GET /state` to see registered wingmen. Set `--transmission-log` to append
frequencies, speech, data and recipients to a JSONL file. The service logs
transmissions to its normal output when no log file is supplied.
