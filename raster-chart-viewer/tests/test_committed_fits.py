"""The committed chart fits (`raster-chart-viewer/fits/`) load and cover the terrains they claim.
DCS World video game add-on: these map a DCS terrain's chart pictures to its own x/z grid."""

from __future__ import annotations

from raster_chart_viewer.__main__ import _DEFAULT_FITS_DIR
from raster_chart_viewer.chartfit import load_fit


def test_every_committed_fit_loads_and_is_named_for_its_terrain() -> None:
    files = sorted(_DEFAULT_FITS_DIR.glob("*.json"))
    assert {f.name for f in files} >= {
        "Syria-32m.json",
        "Caucasus-32m.json",
        "Afghanistan-32m.json",
        "Kola-32m.json",
    }
    for path in files:
        fit = load_fit(path)
        assert path.name == f"{fit.terrain}-{fit.tier}.json"
        assert fit.pieces
