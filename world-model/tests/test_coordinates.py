"""World-model-specific coordinate checks: `dcs_to_wgs84` (the `dcs_coords`
library, Stage 1 of `plans/hq-chart-layers/plan.md`) against the real-world
ARP control points this subproject's many other tests also share
(`control_points.py`). The transform's own behaviour (round-trip, unknown
theatre, beacon self-consistency, live `coord.LOtoLL` points) moved to
`dcs-coords/tests/test_coordinates.py` with the library; this file keeps
only the test that depends on `control_points.py`, which stays here because
it is a world-model test fixture with other consumers
(`test_osm_features.py`, `test_build_validate.py`, `test_ingest_osm.py`,
`test_pipeline_build_region.py`, `test_measure_m7_stage4_perf.py`)."""

import pytest

from control_points import CONTROL_POINTS, ControlPoint, haversine_distance_m
from dcs_coords import dcs_to_wgs84


@pytest.mark.parametrize(
    "point",
    CONTROL_POINTS,
    ids=[p.name for p in CONTROL_POINTS],
)
def test_control_point_within_expected_residual(point: ControlPoint) -> None:
    """Error against published real-world ARPs is expected to be in the
    ~1.0-1.3km range (measured: Damascus 1137.5m, Latakia 1314.1m, Beirut
    962.8m) — this is DCS's own terrain-art placement error relative to
    real-world geodesy, not coordinate-transform error. See
    world-model/research/2026-09-03-m1-coordinate-transform-verification.md
    Findings 3-4. The 1500m threshold comfortably covers the measured range
    with margin without masking a genuine transform regression (which would
    produce errors an order of magnitude larger, per the prior ~327km
    wrong-axis-order failure mode noted in the M1 research)."""
    lat, lon = dcs_to_wgs84(point.theatre, point.dcs_x, point.dcs_z)
    residual_m = haversine_distance_m(lat, lon, point.real_lat, point.real_lon)
    assert residual_m <= point.expected_max_residual_m
