source ./petrobrain.env
# WM-M12 (plans/wm-m12/plan.md): gathers terrain height and surface type
# from the running DCS mission, through the collector, into the theatre's
# <theatre>-full-probe.sqlite in the same directory run-world-model-api.sh
# serves. Needs the LOS Hook deployed on the DCS box.
# WM-M13: derives ridge/valley lines into <theatre>-full.sqlite, created when
# missing.
# --gather-log: JSONL trace of every step (world-model/src/gather/trace.py),
# appended to world-model/logs/gather.jsonl (git-ignored).
pushd ../world-model/
PYTHONPATH=src:../dcs-coords/src .venv/bin/python -m gather \
    --collector http://$DCS_COLLECTOR_IP:7791 \
    --world-model-dir ~/dcs-petrobrain-world-models/ \
    --gather-log logs/gather.jsonl \
    $@
popd
