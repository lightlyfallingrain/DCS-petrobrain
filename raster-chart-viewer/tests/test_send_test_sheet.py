"""`send_test_sheet.py --fit-check`'s label placement (RC-B5). Video game add-on: these are
test marks on a DCS World chart viewer, nothing touches real hardware."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import send_test_sheet as sts


def _write(tmp_path: Path, records: list[dict[str, object]]) -> Path:
    path = tmp_path / "points.json"
    path.write_text(json.dumps(records), "utf-8")
    return path


def _base(**extra: object) -> dict[str, object]:
    return {
        "id": "grid:40N_36E",
        "role": "acceptance",
        "dcs_x": 100.0,
        "dcs_z": 200.0,
        **extra,
    }


def test_label_defaults_east_without_a_named_spot(tmp_path: Path) -> None:
    marks = sts._fit_check_marks(_write(tmp_path, [_base()]), "red")
    assert [m["kind"] for m in marks] == ["circle", "text"]
    assert marks[1]["at"] == [100.0, 200.0 + sts.FIT_CHECK_LABEL_OFFSET_M]


def test_label_goes_where_fit_points_named(tmp_path: Path) -> None:
    marks = sts._fit_check_marks(
        _write(tmp_path, [_base(label_dcs_x=800.0, label_dcs_z=200.0)]), "red"
    )
    assert marks[1]["at"] == [800.0, 200.0]


def test_no_label_draws_the_circle_only(tmp_path: Path) -> None:
    marks = sts._fit_check_marks(_write(tmp_path, [_base(no_label=True)]), "red")
    assert [m["kind"] for m in marks] == ["circle"]


def test_non_finite_label_spot_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "points.json"
    path.write_text(json.dumps([_base(label_dcs_x=1.0)]).replace("1.0", "NaN"), "utf-8")
    with pytest.raises(SystemExit, match="non-finite"):
        sts._fit_check_marks(path, "red")
