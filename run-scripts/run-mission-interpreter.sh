source ./petrobrain.env
# BL-15 Stage 2 (plans/bl15-mission-start/plan-stage2.md, U3): the MI
# service runs in its own Mac terminal tab, started by hand -- questions
# are typed directly into this process's stdin, so it is deliberately
# NOT in launcher/src/launcher/services.py's _MAC table (whose services
# get a stdin pipe that is never written).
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
pushd ../mission-interpreter/
PYTHONPATH=src:../dcs-coords/src .venv/bin/python -m service \
    --host 0.0.0.0 \
    --no-questions \
    "${CHART_VIEWER_ARGS[@]}" \
    $@
popd
