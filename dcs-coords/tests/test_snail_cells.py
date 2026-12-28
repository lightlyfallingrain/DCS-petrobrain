"""Snail cells as point sets: every lattice point falls in exactly one
cell of a depth, checked against the scalar MGRS labelling
(`dcs_to_snail`) rather than against the cell box code itself."""

import numpy as np
import pytest

from dcs_coords import wgs84_to_dcs
from dcs_coords.arrays import in_snail_cell_array
from dcs_coords.mgrs import wgs84_to_mgrs
from dcs_coords.snail import (
    canonical_snail_ref,
    dcs_to_snail,
    parse_snail,
    snail_cell_utm,
    snail_children,
    snail_to_mgrs,
)


def _lattice(
    x0: float, z0: float, half_m: float, step_m: float
) -> tuple[np.ndarray, np.ndarray]:
    axis = np.arange(-half_m, half_m + step_m, step_m)
    xs, zs = np.meshgrid(x0 + axis, z0 + axis, indexing="ij")
    return xs.ravel(), zs.ravel()


@pytest.mark.parametrize(
    "lat, lon",
    [
        (35.0, 36.0),  # UTM zone 36/37 edge, inside the Syria map
        (34.2, 37.1),  # inside zone 37
    ],
)
def test_cells_partition_a_lattice(lat: float, lon: float) -> None:
    x0, z0 = wgs84_to_dcs("Syria", lat, lon)
    xs, zs = _lattice(round(x0, -2), round(z0, -2), 2_500.0, 100.0)
    labels = [
        canonical_snail_ref(dcs_to_snail("Syria", float(x), float(z), 3))
        for x, z in zip(xs, zs)
    ]
    hits = np.zeros(xs.size, dtype=np.int64)
    for ref in sorted(set(labels)):
        inside = in_snail_cell_array("Syria", snail_cell_utm(ref), xs, zs)
        hits += inside
        expected = np.array([label == ref for label in labels])
        assert np.array_equal(inside, expected), ref
    assert np.all(hits == 1)


def test_cell_box_matches_the_worked_example() -> None:
    # "37S CU 5-8-2": east 70.4-74.1 km, north 18.5-22.2 km in the square.
    cell = snail_cell_utm("37S CU 5-8-2")
    assert cell.zone == 37 and cell.north
    assert cell.east_max - cell.east_min == pytest.approx(100_000 / 27)
    assert cell.east_min % 100_000 == pytest.approx(70_370.4, abs=0.1)
    assert cell.north_min % 100_000 == pytest.approx(18_518.5, abs=0.1)


def test_band_edge_gives_one_key() -> None:
    # 32°N splits bands R and S; the square letters are the same either side.
    north = wgs84_to_mgrs(32.001, 35.5).split()
    south = wgs84_to_mgrs(31.999, 35.5).split()
    assert north[1] == south[1] and north[0] != south[0]
    a = canonical_snail_ref(f"{north[0]} {north[1]} 7-7")
    b = canonical_snail_ref(f"{south[0]} {south[1]} 7-7")
    assert a == b


def test_children_tile_their_parent() -> None:
    parent = snail_cell_utm("37S CU 5")
    children = [snail_cell_utm(ref) for ref in snail_children("37S CU 5")]
    area = sum(
        (c.east_max - c.east_min) * (c.north_max - c.north_min) for c in children
    )
    assert area == pytest.approx(
        (parent.east_max - parent.east_min) * (parent.north_max - parent.north_min)
    )
    assert min(c.east_min for c in children) == pytest.approx(parent.east_min)
    assert max(c.north_max for c in children) == pytest.approx(parent.north_max)
    assert [parse_snail(ref)[2] for ref in snail_children("37S CU 5")] == [
        [5, d] for d in range(1, 10)
    ]


def test_children_refused_past_max_depth() -> None:
    with pytest.raises(ValueError):
        snail_children("37S CU " + "-".join(["9"] * 10))


def test_canonical_ref_keeps_the_centre() -> None:
    ref = canonical_snail_ref("37S CU 5-8-2")
    assert snail_to_mgrs(ref) == "37S CU 72222 20370"
