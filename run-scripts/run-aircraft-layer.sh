source ./petrobrain.env
pushd $PETROBRAIN_PATH/aircraft-layer/src && python.exe -m collector --api-host 0.0.0.0 \
    --playback-events-url http://$AUDIO_ADAPTER_IP:7795/playback/events "$@"
popd
