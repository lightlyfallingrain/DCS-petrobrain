source ./petrobrain.env
# WM-M16 (plans/wm-m16/plan.md): optional OpenStreetMap import -- forest and
# other landcover, water, coastline, extra place names -- into the gathered
# <theatre>-full.sqlite that run-world-model-gather.sh fills and
# run-world-model-api.sh serves. Stop the gather process first.
# Prepare the .osm.pbf as in world-model/RUN.md, section 5.

if [ "$1" == "" ]
then
    echo "usage $0 terrain-name [theatre.osm.pbf, absolute or relative to world-model/]"
    exit 1
fi

TERRAIN=$(echo "$1" | tr '[:upper:]' '[:lower:]')
OSM_PBF="${2:-data/raw/osm/$TERRAIN-full/$TERRAIN-theatre.osm.pbf}"

pushd ../world-model/
.venv/bin/python tools/import_osm.py "$TERRAIN" \
    --osm-pbf "$OSM_PBF" \
    --world-model-dir ~/dcs-petrobrain-world-models/ \
    2>&1 | tee "$TERRAIN-osm-import.log"
popd
