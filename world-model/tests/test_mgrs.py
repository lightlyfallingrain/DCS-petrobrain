"""`describe_position`'s `mgrs` field, wired to `dcs_coords.mgrs.wgs84_to_mgrs`.
The library's own MGRS tests (grid references, round-trips, UTM forced zone)
moved to `dcs-coords/tests/test_mgrs.py` with the code; this file keeps only
the one test that depends on world-model's own `query`/`store` packages."""

from pathlib import Path

from dcs_coords import dcs_to_wgs84
from dcs_coords.mgrs import wgs84_to_mgrs
from query.describe import describe_position
from store.writer import open_for_build


def test_describe_position_carries_mgrs(tmp_path: Path) -> None:
    conn = open_for_build(tmp_path / "mgrs_fixture.sqlite")
    try:
        result = describe_position(conn, "Syria", 76278.4, 112793.1)
        lat, lon = dcs_to_wgs84("Syria", 76278.4, 112793.1)
        assert result.mgrs == wgs84_to_mgrs(lat, lon)
    finally:
        conn.close()
