"""`fit.fit_projection` and the run-time projection registry (WM-M17)."""

from collections.abc import Iterator

import pytest
from pyproj import CRS, Transformer

import dcs_coords
from dcs_coords import (
    dcs_to_wgs84,
    has_projection,
    projection_for,
    register_projection,
    wgs84_to_dcs,
)
from dcs_coords.fit import FitRefused, GeoPair, fit_projection
from dcs_coords.projections import (
    THEATRE_PROJECTIONS,
    TmercParams,
    params_from_mapping,
    params_to_mapping,
)

#: pydcs's Mariana Islands parameters (github.com/pydcs/dcs, terrain
#: projections), a theatre outside the registry.
_MARIANAS = TmercParams(
    central_meridian=147,
    false_easting=238417.99999989968,
    false_northing=-1491840.000000048,
    scale_factor=0.9996,
    lat_0=0,
    source="pydcs",
    confidence="provisional",
)

_CENTRES = {
    "Syria": (35.0, 37.5),
    "Afghanistan": (34.0, 66.0),
    "Caucasus": (43.0, 41.5),
    "Kola": (68.0, 28.0),
}


@pytest.fixture(autouse=True)
def _empty_registry(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    monkeypatch.setattr(dcs_coords, "_REGISTERED", {})
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()
    yield
    dcs_coords._dcs_to_wgs84_transformer.cache_clear()
    dcs_coords._wgs84_to_dcs_transformer.cache_clear()


def _pairs(params: TmercParams, lat0: float, lon0: float) -> list[GeoPair]:
    """A 5x5 grid of points 4 degrees across, written to beacons.lua's
    precision (six decimals)."""
    to_dcs = Transformer.from_crs(
        CRS.from_epsg(4326), CRS.from_proj4(params.to_proj4()), always_xy=False
    )
    pairs = []
    for i in range(5):
        for j in range(5):
            lat = round(lat0 - 2.0 + i + 0.137 * j, 6)
            lon = round(lon0 - 2.0 + j + 0.071 * i, 6)
            x, z = to_dcs.transform(lat, lon)
            pairs.append(GeoPair(round(x, 6), round(z, 6), lat, lon))
    return pairs


@pytest.mark.parametrize("theatre", sorted(_CENTRES))
def test_fit_reproduces_registered_theatre(theatre: str) -> None:
    registered = THEATRE_PROJECTIONS[theatre]
    result = fit_projection(_pairs(registered, *_CENTRES[theatre]), "test")
    assert result.params.central_meridian == registered.central_meridian
    # Syria's entry keeps pydcs's unrounded values (within 0.1 mm).
    assert result.params.false_easting == pytest.approx(
        registered.false_easting, abs=1e-3
    )
    assert result.params.false_northing == pytest.approx(
        registered.false_northing, abs=1e-3
    )
    assert result.params.scale_factor == 0.9996
    assert result.params.lat_0 == 0
    assert result.params.confidence == "fitted"
    assert result.max_residual_m < 0.2


def test_fit_rounds_marianas_to_whole_metres() -> None:
    result = fit_projection(_pairs(_MARIANAS, 15.0, 145.0), "test")
    assert result.params.central_meridian == 147
    assert result.params.false_easting == 238418.0
    assert result.params.false_northing == -1491840.0


def test_fit_on_real_kabul_area_beacons() -> None:
    """Real Afghanistan beacons.lua pairs (DCS's own output) reproduce the
    live-confirmed registry entry."""
    registered = THEATRE_PROJECTIONS["Afghanistan"]
    pairs = [
        GeoPair(81018.583527, 277427.106402, 34.545599, 69.290360),
    ]
    to_dcs = Transformer.from_crs(
        CRS.from_epsg(4326), CRS.from_proj4(registered.to_proj4()), always_xy=False
    )
    for lat, lon in (
        (31.5, 65.8),
        (36.7, 67.2),
        (34.2, 62.2),
        (35.0, 71.0),
        (33.0, 68.4),
        (37.1, 70.6),
        (30.4, 63.0),
        (32.6, 66.1),
    ):
        x, z = to_dcs.transform(lat, lon)
        pairs.append(GeoPair(round(x, 6), round(z, 6), lat, lon))
    result = fit_projection(pairs, "test")
    assert result.params.central_meridian == 63
    assert result.params.false_easting == registered.false_easting
    assert result.params.false_northing == registered.false_northing


def test_unplaced_pairs_are_dropped() -> None:
    pairs = _pairs(THEATRE_PROJECTIONS["Syria"], *_CENTRES["Syria"])
    pairs.append(GeoPair(-3879866.0, -9000000.0, 0.0, 0.0))
    result = fit_projection(pairs, "test")
    assert result.pairs == 25
    assert result.params.central_meridian == 39


def test_too_few_pairs_refused() -> None:
    pairs = _pairs(THEATRE_PROJECTIONS["Syria"], *_CENTRES["Syria"])[:7]
    with pytest.raises(FitRefused, match="7 usable pairs"):
        fit_projection(pairs, "test")


def test_inconsistent_pair_refused() -> None:
    pairs = _pairs(THEATRE_PROJECTIONS["Syria"], *_CENTRES["Syria"])
    bad = pairs[3]
    pairs[3] = GeoPair(bad.x + 50.0, bad.z, bad.lat, bad.lon)
    with pytest.raises(FitRefused, match="limit"):
        fit_projection(pairs, "test")


def test_out_of_range_pair_refused() -> None:
    pairs = _pairs(THEATRE_PROJECTIONS["Syria"], *_CENTRES["Syria"])
    pairs.append(GeoPair(0.0, 0.0, 95.0, 30.0))
    with pytest.raises(FitRefused, match="out of range"):
        fit_projection(pairs, "test")


def test_registered_projection_converts_unknown_theatre() -> None:
    assert not has_projection("MarianaIslands")
    with pytest.raises(ValueError):
        dcs_to_wgs84("MarianaIslands", 0.0, 0.0)
    register_projection("MarianaIslands", _MARIANAS)
    assert has_projection("MarianaIslands")
    x, z = wgs84_to_dcs("MarianaIslands", 13.48, 144.79)
    lat, lon = dcs_to_wgs84("MarianaIslands", x, z)
    assert lat == pytest.approx(13.48, abs=1e-8)
    assert lon == pytest.approx(144.79, abs=1e-8)


def test_static_registry_is_never_overridden() -> None:
    before = dcs_to_wgs84("Syria", 0.0, 0.0)
    register_projection("Syria", _MARIANAS)
    assert projection_for("Syria") == THEATRE_PROJECTIONS["Syria"]
    assert dcs_to_wgs84("Syria", 0.0, 0.0) == before


def test_theatre_names_match_ignoring_case() -> None:
    """A terrain folder and a mission may spell a theatre differently."""
    register_projection("SYRIA", _MARIANAS)
    assert projection_for("syria") == THEATRE_PROJECTIONS["Syria"]
    register_projection("MarianaIslands", _MARIANAS)
    assert projection_for("marianaislands") == _MARIANAS
    assert has_projection("MARIANAISLANDS")


def test_reregistering_replaces_cached_transform() -> None:
    register_projection("MarianaIslands", _MARIANAS)
    first = dcs_to_wgs84("MarianaIslands", 0.0, 0.0)
    shifted = TmercParams(
        147, 238418.0 + 1000.0, -1491840.0, 0.9996, 0, "test", "fitted"
    )
    register_projection("MarianaIslands", shifted)
    assert dcs_to_wgs84("MarianaIslands", 0.0, 0.0) != first


def test_params_round_trip_through_a_mapping() -> None:
    params = THEATRE_PROJECTIONS["Kola"]
    assert params_from_mapping(params_to_mapping(params)) == params


@pytest.mark.parametrize(
    "change",
    [
        {"central_meridian": "21"},
        {"false_easting": float("nan")},
        {"scale_factor": 2.0},
        {"central_meridian": 200},
        {"confidence": "guessed"},
        {"source": None},
        {"lat_0": True},
    ],
)
def test_a_malformed_mapping_is_refused(change: dict[str, object]) -> None:
    data = {**params_to_mapping(THEATRE_PROJECTIONS["Kola"]), **change}
    with pytest.raises(ValueError):
        params_from_mapping(data)
