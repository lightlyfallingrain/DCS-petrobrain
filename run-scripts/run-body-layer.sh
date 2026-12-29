source ./petrobrain.env
# --waypoint-api-host 0.0.0.0: the waypoint API (port 7805) is on the LAN
# (plans/waypoints/plan.md, amendment 2, Q5) -- mission-interpreter's Send
# reaches it at $BODY_LAYER_IP. Same 0.0.0.0 choice run-mission-interpreter.sh
# makes: nothing ties the two services to one machine.
# --audio-events-host 0.0.0.0: audio-adapter reports when each spoken line
# ends (port 7806) from $AUDIO_ADAPTER_IP, the same LAN choice
# (plans/ac-b6-playback-stopped/plan.md). The collector pushes cockpit
# events (launch_authorized) to the same listener.
pushd ../body-layer/
PYTHONPATH=src:../world-model/src:../dcs-coords/src .venv/bin/python -m body \
    --aircraft-layer-url http://$DCS_COLLECTOR_IP:7791 \
    --audio-adapter-url http://$AUDIO_ADAPTER_IP:7795 \
    --brain-client http --brain-url http://$BRAIN_CLIENT_IP:7796 \
    --mission-interpreter-url http://$MISSION_INTERPRETER_IP:7802 \
    --radio-url http://$RADIO_IP:7808 \
    --world-model-dir ~/dcs-petrobrain-world-models/ \
    --waypoint-api-host 0.0.0.0 \
    --audio-events-host 0.0.0.0 \
    --forest-occlusion \
    $@
popd
