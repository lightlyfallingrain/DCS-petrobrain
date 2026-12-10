source ./petrobrain.env
pushd ../body-layer/
PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python -m body \
    --aircraft-layer-url http://$DCS_COLLECTOR_IP:7791 \
    --audio-adapter-url http://$AUDIO_ADAPTER_IP:7795 \
    --brain-client http --brain-url http://$BRAIN_CLIENT_IP:7796 \
    --mission-interpreter-url http://$MISSION_INTERPRETER_IP:7802 \
    --world-model-dir ~/dcs-petrobrain-world-models \
    --eyesight-view \
    --eyesight-view-radius-m 5000 \
    --pov-view \
    --speech-log logs/dcs-speech.jsonl \
    --slew-trace logs/dcs-slew-trace.jsonl \
    $@
popd
