"""`tools/fit_chart.py`'s results rebuild keeps the navaid gate's rings.

Needs the tool's own `fit` extra (`pyproj`) and `dcs_coords` on the path,
so it skips in an environment that only has the runtime's dependencies.
Video game add-on context: a navaid here is a simulated DCS World radio
beacon."""

from __future__ import annotations

import pytest

pytest.importorskip("pyproj")
pytest.importorskip("dcs_coords")

import fit_chart

RINGS = [{"id": "KTN.NDB", "ring_px": [1.0, 2.0], "radius_px": 93.8}]


def test_a_rebuild_keeps_the_rings_already_on_the_server() -> None:
    rebuilt = fit_chart._carry_navaid_gate(
        {"cells": []}, {"results": {"cells": ["old"], "navaid_gate": RINGS}}
    )
    assert rebuilt == {"cells": [], "navaid_gate": RINGS}


@pytest.mark.parametrize("body", [None, {}, {"results": None}, {"results": {}}])
def test_a_rebuild_without_rings_is_unchanged(body: object) -> None:
    assert fit_chart._carry_navaid_gate({"cells": []}, body) == {"cells": []}
