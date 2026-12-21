source ./petrobrain.env
# --body-layer-url: body-layer's event listener (run-body-layer.sh, port 7806)
# at $BODY_LAYER_IP, where each spoken line's end is reported. Unset → flag
# omitted, Petrovich paces speech on his word-count estimate.
BODY_LAYER_ARGS=()
if [ -n "$BODY_LAYER_IP" ]; then
    BODY_LAYER_ARGS=(--body-layer-url "http://$BODY_LAYER_IP:7806")
fi
pushd ../audio-adapter/ && PYTHONPATH=src .venv/bin/python -m audio_adapter \
    --host 0.0.0.0 \
    --whisper-model ~/whisper-models/ggml-small.en.bin \
    --target aircraft-layer --aircraft-layer-url http://$DCS_COLLECTOR_IP:7791 \
    "${BODY_LAYER_ARGS[@]}" \
    "$@"
popd
