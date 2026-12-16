source ./petrobrain.env
# The MI service never reads stdin: its questions console was retired by
# BL-B12 (user, 2026-12-16: "all interaction is to be via briefing page"),
# so it runs from launcher/src/launcher/services.py's _MAC table.
#
# --host 0.0.0.0: body-layer reaches this service at
# $MISSION_INTERPRETER_IP (run-body-layer.sh), and nothing ties the two to
# one machine -- body-layer also runs from the WSL launcher (user,
# 2026-12-07: "nothing forces MI to run on same computer as body layer").
# Same choice run-brain.sh makes for the same reason.
#
# --world-model-url's own default (127.0.0.1:7792) matches
# run-world-model-api.sh, which still has to run on this same machine;
# pass --world-model-url via $@ if it does not.
#
# --chart-viewer-url: the brief page's Map tab embeds the raster chart
# viewer (run-chart-viewer.sh, port 7801) at $CHART_VIEWER_IP. Unset ->
# flag omitted, the Map tab says it is not configured.
CHART_VIEWER_ARGS=()
if [ -n "$CHART_VIEWER_IP" ]; then
    CHART_VIEWER_ARGS=(--chart-viewer-url "http://$CHART_VIEWER_IP:7801/")
fi
# --body-layer-url: the body-layer waypoint API (run-body-layer.sh, port 7805)
# at $BODY_LAYER_IP. Unset → flag omitted, Send answers 503.
BODY_LAYER_ARGS=()
if [ -n "$BODY_LAYER_IP" ]; then
    BODY_LAYER_ARGS=(--body-layer-url "http://$BODY_LAYER_IP:7805/")
fi
pushd ../mission-interpreter/
PYTHONPATH=src:../dcs-coords/src .venv/bin/python -m service \
    --host 0.0.0.0 \
    "${CHART_VIEWER_ARGS[@]}" \
    "${BODY_LAYER_ARGS[@]}" \
    $@
popd
