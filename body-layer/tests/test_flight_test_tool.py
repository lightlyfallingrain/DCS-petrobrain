"""`tools/flight_test.py` (testing aid; DCS World video game add-on): the measured-IAS
fallback and the `law` command's own input check. The rest of the tool talks to a live
collector and is exercised in flight, not here."""

from __future__ import annotations

import argparse
import importlib.util
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import pytest

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "flight_test.py"


def _load() -> ModuleType:
    spec = importlib.util.spec_from_file_location("flight_test_tool", _TOOL)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules["flight_test_tool"] = module
    spec.loader.exec_module(module)
    return module


ft = _load()


def test_with_ias_falls_back_to_the_measured_speed() -> None:
    row: dict[str, Any] = {"ias": None, "m_ias": 50.0}
    assert ft.with_ias(row)["ias"] == pytest.approx(180.0)


def test_with_ias_reads_the_measured_speed_alone() -> None:
    """BL-B154 Stage 8 (plan 1.28 (2)): the trace's own `ias` is not read."""
    row: dict[str, Any] = {"ias": 200.0, "m_ias": 50.0}
    assert ft.with_ias(row)["ias"] == pytest.approx(180.0)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, True, "50", None])
def test_with_ias_never_turns_a_non_finite_speed_into_a_number(bad: object) -> None:
    """A non-finite or non-numeric `m_ias` leaves `ias` empty, so the guard and the settle
    check see "no speed" rather than a confident wrong one."""
    row: dict[str, Any] = {"m_ias": bad, "ias": 200.0}
    assert ft.with_ias(row).get("ias") is None


@pytest.mark.parametrize("value", [None, math.nan, math.inf, -math.inf])
def test_law_refuses_a_missing_or_non_finite_value_before_sending(
    value: float | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    sent: list[object] = []
    monkeypatch.setattr(ft, "_call", lambda *a: sent.append(a))
    with pytest.raises(SystemExit):
        ft.cmd_law(argparse.Namespace(key="k_rate_pitch", value=value))
    assert sent == []
