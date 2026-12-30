source ./petrobrain.env
# --body-events-url: body-layer's event listener (run-body-layer.sh, port
# 7806) at $BODY_LAYER_IP, where cockpit events such as launch_authorized
# are pushed. Unset → flag omitted, no push.
# --dcs-install (WM-M14, WM-M15): serves each theatre's towns.lua and
# beacons.lua to world-model's gatherer, read-only. python.exe needs the
# Windows form of the WSL path. Unset → flag omitted, no towns or navaids.
DCS_INSTALL_WIN=${DCS_INSTALL_PATH:+$(wslpath -w "$DCS_INSTALL_PATH")}
pushd $PETROBRAIN_PATH/aircraft-layer/src && python.exe -m collector --api-host 0.0.0.0 \
    --playback-events-url http://$AUDIO_ADAPTER_IP:7795/playback/events \
    ${BODY_LAYER_IP:+--body-events-url http://$BODY_LAYER_IP:7806/aircraft/events} \
    ${DCS_INSTALL_WIN:+--dcs-install "$DCS_INSTALL_WIN"} "$@"
popd
