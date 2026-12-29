source ./petrobrain.env
cd ../radio/ || exit 1
PYTHONPATH=src exec .venv/bin/python -m flight_radio \
    --host 0.0.0.0 \
    --aircraft-layer-url "http://$DCS_COLLECTOR_IP:7791" \
    --audio-adapter-url "http://$AUDIO_ADAPTER_IP:7795" \
    "$@"
