"""BL-B154 Stage 0: the replay tool (`aircraft-layer/tools/replay_one_law.py`) against a
synthetic trace, since the real logs are not in the repository.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the trace stands in
for a log of the simulated Mi-24P.

The tool lives outside `src/` (a development tool, plan section 6), so it is loaded by path."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

_TOOL = Path(__file__).resolve().parent.parent / "tools" / "replay_one_law.py"


def _load_tool() -> ModuleType:
    spec = importlib.util.spec_from_file_location("replay_one_law", _TOOL)
    assert spec is not None and spec.loader is not None
    tool = importlib.util.module_from_spec(spec)
    sys.modules["replay_one_law"] = tool
    spec.loader.exec_module(tool)
    return tool


tool = _load_tool()

_HZ = 30.0
_STEP_T = 3.0
_STEP = 0.05
#: The synthetic aircraft: the cockpit follows the written step 3 steps (0.1 s) later, the pitch
#: acceleration follows the cockpit 2 steps later at 60 deg/s^2 per 1.0 of stick.
_COCKPIT_LAG = 3
_RESPONSE_LAG = 2
_EFFECT = 60.0


def _synthetic_trace() -> list[str]:
    n = int(10.0 * _HZ)
    written = [_STEP if _STEP_T <= i / _HZ < _STEP_T + 1.0 else 0.0 for i in range(n)]
    cockpit = [
        0.1 + (written[i - _COCKPIT_LAG] if i >= _COCKPIT_LAG else 0.0)
        for i in range(n)
    ]
    lines = ["noise before the trace", "flight take t=0.000 law=rules"]
    for i in range(n):
        t = i / _HZ
        ck = cockpit[i]
        qd = _EFFECT * (cockpit[i - _RESPONSE_LAG] - 0.1) if i >= _RESPONSE_LAG else 0.0
        stepping = written[i] != 0.0
        lines.append(
            f"t={t:.3f} mode=active law=rules fdt=0.0083 nfr=4 m_ias={200.0 / 3.6:.4f} "
            f"n_hat=1.0000 ck_p={ck:.4f} ck_r=0.0000 ck_c=nil ck_y=0.0000 qd={qd:.4f} "
            f"pd=0.0000 rd=nan au_lift=nil "
            f"sa={'step' if stepping else 'rest'} sa_axis={'pitch' if stepping else 'nil'} "
            f"sa_off={written[i] if stepping else 'nil'}"
        )
    return lines


def test_parse_reads_numbers_nil_and_non_finite() -> None:
    record = tool.parse_line("t=1.5 a=2 b=nil c=nan d=inf e=-inf f=rules g=-0.0000")
    assert record == {
        "t": 1.5,
        "a": 2.0,
        "b": None,
        "c": None,
        "d": None,
        "e": None,
        "f": "rules",
        "g": 0.0,
    }
    assert tool.parse_line("flight take t=0.0") is None


def test_timing_gives_the_frame_rate() -> None:
    records = tool.parse_trace(_synthetic_trace())
    timing = tool.timing(records)
    assert timing.step_dt_median_s == pytest.approx(1.0 / _HZ, rel=0.02)
    assert timing.frame_dt_median_s == pytest.approx(0.0083)
    assert timing.frame_rate_median_hz == pytest.approx(4.0 * _HZ, rel=0.02)


def test_a_written_step_gives_its_delays_and_effect_beside_the_matrix() -> None:
    records = tool.parse_trace(_synthetic_trace())
    events = tool.step_events(records)
    assert [(e.axis, e.size) for e in events] == [("pitch", _STEP)]
    assert events[0].t == pytest.approx(_STEP_T, abs=0.5 / _HZ)
    result = tool.measure_step(records, events[0])
    assert result.cockpit_delay_s == pytest.approx(_COCKPIT_LAG / _HZ, abs=0.5 / _HZ)
    assert result.response_delay_s == pytest.approx(
        (_COCKPIT_LAG + _RESPONSE_LAG) / _HZ, abs=0.5 / _HZ
    )
    assert result.effect == pytest.approx(_EFFECT, rel=0.15)
    # Pitch at 200 km/h and 1 g: k_V 0.99 x (29 + 30 x 1).
    assert result.cell == pytest.approx(0.99 * 59.0)
    assert result.ratio == pytest.approx(_EFFECT / (0.99 * 59.0), rel=0.15)


def test_matrix_cells_follow_speed_and_bound_the_load() -> None:
    assert tool.matrix_cell("pitch", 50.0, 1.0) == pytest.approx(1.07 * 59.0)
    assert tool.matrix_cell("pitch", 400.0, 1.0) == pytest.approx(0.89 * 59.0)
    # Load bounded to 0.5 .. 2.0 g before it enters a cell, as the law bounds it.
    assert tool.matrix_cell("roll", 200.0, 5.0) == pytest.approx(60.0 + 92.0 * 2.0)
    assert tool.matrix_cell("roll", 200.0, -1.0) == pytest.approx(60.0 + 92.0 * 0.5)
    assert tool.matrix_cell("pedals", 175.0, None) == pytest.approx(-22.5)
    assert tool.matrix_cell("collective", 200.0, None) == pytest.approx(5.5)
    assert tool.matrix_cell("pitch", 200.0, None) is None


def test_movements_follow_the_stickpace_run_definition() -> None:
    """Two movements: 0.1 up over 0.5 s, then 0.02 down over 0.1 s; a still stretch between."""
    xs = [0.0] * 10
    xs += [0.0 + 0.1 * k / 15 for k in range(1, 16)]
    xs += [0.1] * 10
    xs += [0.1 - 0.02 * k / 3 for k in range(1, 4)]
    xs += [0.08] * 10
    records = [{"t": i / _HZ, "ck_p": x} for i, x in enumerate(xs)]
    moves = tool.movements(records, "ck_p")
    assert [round(m.size, 4) for m in moves] == [0.1, 0.02]
    assert moves[0].duration_s == pytest.approx(15 / _HZ)
    assert moves[0].peak_rate == pytest.approx(0.1 / 15 * _HZ)
    assert moves[1].average_rate == pytest.approx(0.02 / (3 / _HZ))


def test_the_report_runs_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    trace = tmp_path / "aircraft_layer_flight_trace.log"
    trace.write_text("\n".join(_synthetic_trace()) + "\n", encoding="utf-8")
    assert tool.main([str(trace), "--movements"]) == 0
    out = capsys.readouterr().out
    assert "frame rate 12" in out  # 4 frames per 1/30 s step, times rounded to 1 ms
    assert "pitch +0.050 | 3.00 | 200 | 1.00 |" in out
    assert "stick (ck_p):" in out
