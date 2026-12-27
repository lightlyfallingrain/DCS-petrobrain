# Simulated intra-flight radio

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

Use `GET /state` to see registered wingmen. Set `--transmission-log` to append
frequencies, speech, data and recipients to a JSONL file. The service logs
transmissions to its normal output when no log file is supplied.
