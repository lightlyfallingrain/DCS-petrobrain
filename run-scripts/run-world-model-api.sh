source ./petrobrain.env
# BL-15 Stage 2 (plans/bl15-mission-start/plan-stage2.md Stage 3): the
# multi-theatre mode -- same --world-model-dir run-body-layer.sh already
# points at, so both processes share one directory of per-theatre
# <theatre.lower()>-full.sqlite stores. Mac-only (see launcher/src/
# launcher/services.py's _MAC table) -- the single-theatre --db/--theatre
# mode has no run script of its own; use it by hand if you ever need it.
pushd ../world-model/
PYTHONPATH=src:../dcs-coords/src .venv/bin/python -m api \
    --world-model-dir ~/dcs-petrobrain-world-models/ \
    $@
popd
