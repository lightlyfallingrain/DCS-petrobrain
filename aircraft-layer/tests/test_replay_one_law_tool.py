"""BL-B154 Stage 0: the replay tool (`aircraft-layer/tools/replay_one_law.py`) against a
synthetic trace, since the real logs are not in the repository.

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the trace stands in
for a log of the simulated Mi-24P.

The tool lives outside `src/` (a development tool, plan section 6), so it is loaded by path."""

from __future__ import annotations

import importlib.util
import itertools
import json
import math
import re
import shutil
import subprocess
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
    # The lift cell of plan 1.13 (Stage 1): 6.5 level, times cos(bank) * cos(nose), not under half.
    assert tool.matrix_cell("collective", 200.0, None) == pytest.approx(6.5)
    assert tool.matrix_cell("collective", 200.0, None, 40.0, 0.0) == pytest.approx(
        6.5 * math.cos(math.radians(40.0))
    )
    assert tool.matrix_cell("collective", 200.0, None, 80.0, 30.0) == pytest.approx(
        3.25
    )
    assert tool.matrix_cell("pitch", 200.0, None) is None


def test_the_matrix_equals_the_laws_profile() -> None:
    """The tool's copy of the matrix is the one law's `one_law` block, held equal here because
    the tool reads no Lua for its step report."""
    exe = next(
        (f for t in ("luajit", "lua5.5", "lua5.1", "lua") if (f := shutil.which(t))),
        None,
    )
    if exe is None:
        pytest.skip("no Lua interpreter on PATH")
    profile = _TOOL.parent.parent / "dcs-export" / "Petrobrain" / "flight_profile.lua"
    script = (
        f'local c = dofile("{profile.as_posix()}").PROFILES["Mi-24P"].one_law\n'
        "print(c.a_p, c.b_p, c.a_r, c.b_r, c.lift_cell, c.lift_cos_min, c.load_min_g, c.load_max_g)\n"
        "for _, kv in ipairs(c.k_v_table) do print(kv[1], kv[2]) end\n"
    )
    out = subprocess.run(
        [exe, "-e", script], capture_output=True, text=True, check=True
    ).stdout.split()
    values = [float(v) for v in out]
    assert values[:8] == [
        tool._A_P,
        tool._B_P,
        tool._A_R,
        tool._B_R,
        tool._LIFT,
        tool._LIFT_COS_MIN,
        *tool._LOAD_BOUND,
    ]
    assert [tuple(values[8 + 2 * i : 10 + 2 * i]) for i in range(6)] == list(tool._K_V)


def _json_trace(kind: str | None) -> list[str]:
    """The synthetic trace as a debug flight's JSON lines, the step coming through the debug API
    (`dbg_axis`/`dbg_off`), which shows one row before the written command (`out_pitch`)."""
    n = int(10.0 * _HZ)
    written = [_STEP if _STEP_T <= i / _HZ < _STEP_T + 1.0 else 0.0 for i in range(n)]
    cockpit = [
        0.1 + (written[i - _COCKPIT_LAG] if i >= _COCKPIT_LAG else 0.0)
        for i in range(n)
    ]
    lines = [json.dumps({"kind": "ack", "t": 0.0, "seq": 1})]
    for i in range(n):
        announced = written[i + 1] if i + 1 < n else 0.0
        row: dict[str, object] = {
            "t": i / _HZ,
            "mode": "active",
            "m_ias": 200.0 / 3.6,
            "n_hat": 1.0,
            "bank": 0.0,
            "pitch": 0.0,
            "out_pitch": 0.1 + written[i],
            "ck_p": cockpit[i],
            "qd": _EFFECT * (cockpit[i - _RESPONSE_LAG] - 0.1)
            if i >= _RESPONSE_LAG
            else 0.0,
            "dbg_axis": "pitch" if announced else None,
            "dbg_off": announced if announced else None,
        }
        if kind is not None:
            row["kind"] = kind
        lines.append(json.dumps(row))
    return lines


@pytest.mark.parametrize("kind", ["trace", None])
def test_a_debug_api_step_in_a_json_trace_is_dated_from_the_written_command(
    kind: str | None,
) -> None:
    """(x), amendment 3: the tool reads a debug flight's JSON lines, with or without a `kind`
    field (flight 2's rows have none; other kinds are skipped), finds the debug API's steps, and
    dates each from the row where the written command changes, one row after `dbg_off`."""
    records = tool.parse_trace(_json_trace(kind))
    assert len(records) == int(10.0 * _HZ)
    events = tool.step_events(records)
    assert [(e.axis, e.size) for e in events] == [("pitch", _STEP)]
    assert events[0].t == pytest.approx(_STEP_T, abs=0.1 / _HZ)
    result = tool.measure_step(records, events[0])
    assert result.cockpit_delay_s == pytest.approx(_COCKPIT_LAG / _HZ, abs=0.5 / _HZ)
    assert result.effect == pytest.approx(_EFFECT, rel=0.15)


def test_the_one_law_replays_a_trace_one_step_ahead() -> None:
    """Plan section 6, "Whole-sortie replay": the one law stepped over a steady synthetic trace
    asks no movement, reads control left, and never hands back."""
    if tool._lua_executable() is None:
        pytest.skip("no Lua interpreter on PATH")
    rows: list[tool.Record] = []
    for i in range(200):
        rows.append(
            {
                "t": i / 26.0,
                "pitch": -2.3,
                "bank": 0.0,
                "psi": 10.0,
                "m_ias": 200.0 / 3.6,
                "m_tas": 200.0 / 3.6,
                "vec_u": 0.0,
                "m_agl": 500.0,
                "m_alt": 600.0,
                "qb": 0.0,
                "pb": 0.0,
                "rb": 0.0,
                "thetadot": 0.0,
                "phidot": 0.0,
                "psidot": 0.0,
                "a_f": 0.0,
                "a_r": 0.0,
                "a_u": 0.0,
                "ball": 0.03,
                "au_y": 1.0,
                "aoa": -2.3,
                "rot42": 95.0 / 110.0,
                "eng40": 92.0 / 110.0,
                "eng41": 93.0 / 110.0,
                "ck_p": 0.05,
                "ck_r": -0.02,
                "ck_c": -0.4,
                "ck_y": 0.1,
            }
        )
    steps = tool.run_law(rows)
    assert len(steps) > 150
    assert all(s.handback is None for s in steps)
    assert all(s.left is not None and s.left > 0.8 for s in steps)
    for s in steps:
        for c, u in zip(s.cmd, s.cockpit, strict=True):
            assert c is not None and u is not None and abs(c - u) < 1e-6
    report = tool.law_report(steps)
    assert report[0].startswith("one law, one step ahead:")


def test_the_aircraft_option_runs_the_mi8_profile_end_to_end() -> None:
    """BL-21 stage 2f: `--aircraft`/`aircraft=` selects the replayed profile (default
    "Mi-24P" unchanged); "Mi-8MT" steps the law against its own shipped profile without
    erroring, and the driver it builds names the right `PROFILES` key."""
    assert 'PROFILES["Mi-8MT"]' in tool._law_driver("Mi-8MT")
    assert 'PROFILES["Mi-24P"]' in tool._law_driver("Mi-24P")
    if tool._lua_executable() is None:
        pytest.skip("no Lua interpreter on PATH")
    rows: list[tool.Record] = []
    for i in range(50):
        rows.append(
            {
                "t": i / 26.0,
                "pitch": -2.3,
                "bank": 0.0,
                "psi": 10.0,
                "m_ias": 150.0 / 3.6,
                "m_tas": 150.0 / 3.6,
                "vec_u": 0.0,
                "m_agl": 500.0,
                "m_alt": 600.0,
                "qb": 0.0,
                "pb": 0.0,
                "rb": 0.0,
                "thetadot": 0.0,
                "phidot": 0.0,
                "psidot": 0.0,
                "a_f": 0.0,
                "a_r": 0.0,
                "a_u": 0.0,
                "ball": 0.0,
                "au_y": 1.0,
                "aoa": -2.3,
                "rot42": 95.0 / 110.0,
                "eng40": 92.0 / 110.0,
                "eng41": 93.0 / 110.0,
                "ck_p": 0.05,
                "ck_r": -0.02,
                "ck_c": -0.4,
                "ck_y": 0.1,
            }
        )
    steps = tool.run_law(rows, "Mi-8MT")
    assert len(steps) > 30
    assert all(s.handback is None for s in steps)


def test_flown_seat_uses_the_aircrafts_own_affine_not_a_bare_sign() -> None:
    """The Mi-8's collective is `command = 1 - 2 * argument` (point 2), not a bare sign: the
    seat match and the law row it builds must use the full affine, or the collective read is
    wrong even though pitch/roll/pedals (a bare sign there) still match by chance."""
    out_c = -0.5  # command domain, written
    arg_c = (1.0 - out_c) / 2.0  # argument that affine-maps to out_c
    records: list[tool.Record] = [
        {
            "a180": 0.0,
            "a181": 0.0,
            "a191": arg_c,
            "a266": 0.0,
            "out_pitch": 0.0,
            "out_roll": 0.0,
            "out_collective": out_c,
            "out_pedals": 0.0,
        }
    ]
    assert tool._flown_seat(records, "Mi-8MT") == "pilot"
    rows = tool._law_rows(records, "Mi-8MT")
    k = tool._LAW_FIELDS.index("seat_c")
    assert float(rows[0].split()[k]) == pytest.approx(out_c)


@pytest.mark.parametrize(
    ("gauges", "raises"),
    [
        ({"tq": 60.0, "tq_lamp": 0.0}, True),
        ({"tq": 60.0, "tq_lamp": 1.0}, False),
        ({}, False),
    ],
)
def test_the_gazelles_own_gauges_reach_the_law(
    gauges: dict[str, float], raises: bool
) -> None:
    """The Gazelle's rotor, engine and torque come from the trace's own percentages: the raw
    arguments 42, 40 and 41 are other instruments there (here: a stopped rotor). Sinking under a
    level goal, the law raises the collective -- not with the lamp lit, nor without a gauge."""
    if tool._lua_executable() is None:
        pytest.skip("no Lua interpreter on PATH")
    rows: list[tool.Record] = []
    for i in range(50):
        row: tool.Record = {
            "t": i / 26.0, "pitch": -1.0, "bank": 0.0, "psi": 10.0, "m_ias": 130.0 / 3.6,
            "m_tas": 130.0 / 3.6, "vec_u": -3.0, "m_agl": 300.0, "m_alt": 400.0,
            "qb": 0.0, "pb": 0.0, "rb": 0.0, "a_f": 0.0, "a_r": 0.0, "a_u": 0.0,
            "ball": 0.0, "aoss": 0.0, "au_y": 1.0, "aoa": -1.0,
            "rot42": 0.0, "eng40": 0.0, "eng41": 0.0, "rpm": 99.0, "eng": 100.0,
            "a74": 0.05, "a71": -0.1, "a104": 0.4, "a266": 0.0, **gauges,
        }  # fmt: skip
        rows.append(row)
    steps = tool.run_law(rows, "SA342")
    assert len(steps) > 30
    assert all(s.handback is None for s in steps)
    last = steps[-1]
    assert last.cockpit == pytest.approx((-0.05, -0.1, -0.2, 0.0), abs=1e-4)
    assert last.cmd[2] is not None and last.cockpit[2] is not None
    assert (last.cmd[2] > last.cockpit[2] + 1e-4) is raises, last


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


def test_the_references_are_read_from_the_laws_own_trace() -> None:
    """Plan 1.14, D4-4: the law's reference fields give how often each clock was slowed, the
    steered heading's offset from the nose (across north), and the sideslip at rest; a trace
    flown before them gives nothing."""
    rows: list[tool.Record] = [
        {
            "t": i / 26.0,
            "psi": 359.0,
            "ol_psi_s": 1.0 if i < 2 else 359.0,
            "ol_wait": 0.5 if i == 0 else 1.0,
            "ol_wait_spd": 0.0 if i == 1 else 1.0,
            "ol_wait_h": 1.0,
            "ol_beta_rest": 1.5 if i else -0.5,
        }
        for i in range(4)
    ]
    lines = tool.reference_report(rows)
    assert lines[0] == "references, from the law's own trace: 4 steps"
    assert "heading clock slowed 25.00 % of steps, stopped 0.00 %" in lines
    assert "speed clock slowed 25.00 % of steps, stopped 25.00 %" in lines
    assert "height clock slowed 0.00 % of steps, stopped 0.00 %" in lines
    assert any(line.endswith("largest 2.00 deg") for line in lines)
    assert "sideslip at rest: -0.50 to +1.50 deg" in lines
    assert tool.reference_report([{"t": 0.0, "psi": 10.0}]) == []


def test_the_law_replay_hands_the_sideslip_over() -> None:
    """The `--law` driver passes the trace's `aoss` to the law as its sideslip."""
    assert "aoss" in tool._LAW_FIELDS
    assert "sideslip_deg = r.aoss, sideslip_valid = r.aoss ~= nil" in tool._law_driver(
        "Mi-24P"
    )


_DT = 0.038


def _height_change_rows(share: float, lag_rows: int) -> list[tool.Record]:
    """A 20 s climb asked as a smooth pulse of upward acceleration; the synthetic aircraft makes
    `share` of it `lag_rows` rows later. The goal goes from 500 to 520 m at row 10."""
    n = int(30.0 / _DT)
    asked = [
        1.5 * math.sin(math.pi * (i - 10) * _DT / 4.0)
        if 10 <= i < 10 + int(8.0 / _DT)
        else 0.0
        for i in range(n)
    ]
    rows: list[tool.Record] = []
    w, h = 0.0, 500.0
    for i in range(n):
        a = share * asked[i - lag_rows] if i >= lag_rows else 0.0
        w += a * _DT
        h += w * _DT
        rows.append(
            {
                "t": i * _DT,
                "alt_ref": "agl",
                "alt_goal_m": 500.0 if i < 10 else 520.0,
                "m_agl": h,
                "v_u": w,
                "ol_a_u": asked[i],
            }
        )
    return rows


def test_the_lift_rows_delivery_is_read_per_height_change() -> None:
    """Plan 1.15 (3), D5-5: per height change, the achieved upward acceleration over the asked
    one and how late, as `bench/height_lag.py` read card 1 (0.74, 0.23 s)."""
    fit = tool.delivery(
        [
            (_num(r, "t"), _num(r, "v_u"), _num(r, "ol_a_u"))
            for r in _height_change_rows(0.74, 6)
        ]
    )
    assert fit is not None
    gain, lag = fit
    assert gain == pytest.approx(0.74, abs=0.02)
    assert lag == pytest.approx(6 * _DT, abs=_DT)
    lines = tool.change_report(_height_change_rows(1.0, 3))
    assert len(lines) == 1
    assert lines[0].startswith("height change at t 0.4 s: +20.0 m; past ")
    found = re.search(
        r"achieved upward acceleration ([\d.]+) x asked, ([\d.]+) s later", lines[0]
    )
    assert found is not None, lines
    assert float(found.group(1)) == pytest.approx(1.0, abs=0.02)
    assert float(found.group(2)) == pytest.approx(3 * _DT, abs=_DT)
    # Too short, or nothing asked: no fit, never a made-up number.
    assert tool.delivery([(0.0, 0.0, 1.0)] * 5) is None
    assert tool.delivery([(i * _DT, 0.0, 0.0) for i in range(200)]) is None


def _num(record: tool.Record, label: str) -> float:
    value = tool.num(record, label)
    assert value is not None
    return value


def test_a_speed_change_gives_the_lowest_nose_and_its_reversals() -> None:
    """Plan 1.15 (6) and (7): per speed change, how far past and back through the goal, the
    lowest nose (U80: not below -10 deg) and the reversals of the nose by more than 2 deg (card
    1's 200 to 250 km/h: -14, -4, -14, -7 deg, three)."""
    path = [-1.7, -14.3, -4.3, -14.2, -6.6, -6.0, -4.6]
    noses: list[float] = []
    for a, b in itertools.pairwise(path):
        noses.extend(a + (b - a) * k / 20.0 for k in range(20))
    rows: list[tool.Record] = []
    for i, nose in enumerate(noses):
        ias = min(250.6, 200.0 + 2.0 * i) if i < 100 else 250.0
        rows.append(
            {
                "t": i * 0.1,
                "speed_goal": 200.0 / 3.6 if i < 2 else 250.0 / 3.6,
                "ias": ias,
                "pitch": nose,
            }
        )
    lines = tool.change_report(rows)
    assert lines == [
        (
            "speed change at t 0.2 s: +50 km/h; past 0.60 km/h, back through 0.00 km/h;"
            " lowest nose -14.3 deg; early nod 10.00 deg at 1.8 s; nose reversals over 2 deg: 3"
        )
    ]
    # A nose that only goes down and comes back once reverses once; a still nose never.
    assert tool._nose_reversals([0.0, -5.0, -9.0, -3.0, -2.5]) == 1
    assert tool._nose_reversals([-1.0, -1.5, -1.2, -2.9, -1.0]) == 0
    assert tool._nose_reversals([]) == 0


def test_the_early_nod_of_a_speed_change() -> None:
    """Plan 1.17 (2), D7-4: the early nod is how far the nose comes back from its first turning
    point in the first 12 s, beside when that was. Card 4's 150 to 250 km/h shape: down to -7.35
    deg at 3.9 s, back to -5.20 deg at 7.2 s, then on down (2.15 deg); a slow-down's nose goes
    up first; a nose that only goes one way, a turn under 0.1 deg, or one after 12 s reads none,
    and so does a nose that never leaves its start by 0.5 deg."""

    def shape(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
        out: list[tuple[float, float]] = []
        for (ta, na), (tb, nb) in itertools.pairwise(points):
            steps = round((tb - ta) / 0.04)
            out.extend(
                (ta + (tb - ta) * k / steps, na + (nb - na) * k / steps)
                for k in range(steps)
            )
        out.append(points[-1])
        return out

    card4 = shape([(0.0, -0.3), (3.9, -7.35), (7.2, -5.20), (20.0, -8.9), (35.0, -4.5)])
    nod = tool.early_nod(card4, speed_up=True)
    assert nod is not None
    assert nod[0] == pytest.approx(2.15)
    assert nod[1] == pytest.approx(3.9, abs=0.05)
    slow = shape([(0.0, -4.5), (5.0, 2.0), (8.0, 0.5), (30.0, 3.0)])
    slow_nod = tool.early_nod(slow, speed_up=False)
    assert slow_nod is not None and slow_nod[0] == pytest.approx(1.5)
    assert tool.early_nod(shape([(0.0, 0.0), (20.0, -9.0)]), speed_up=True) is None
    assert (
        tool.early_nod(
            shape([(0.0, 0.0), (4.0, -7.0), (6.0, -6.95), (20.0, -9.0)]), True
        )
        is None
    )
    assert tool.early_nod(shape([(0.0, 0.0), (13.0, -7.0), (16.0, -5.0)]), True) is None
    assert tool.early_nod(shape([(0.0, 0.0), (4.0, -0.4), (8.0, 0.0)]), True) is None
    assert tool.early_nod([], speed_up=True) is None


# Amendment 6 (plan 1.16 (2), (6), (8)): per height change, the lift the aircraft gave, the
# collective, the vertical speed, inside 2 m for good, the height clock, and the plan drawn for
# the rate held.


def _climb_rows(cell: float, z_w: float, *, clock: float = 1.0) -> list[tool.Record]:
    """A 100 m climb at 200 km/h whose upward acceleration is exactly `cell` x the collective
    moved - `z_w` x the vertical speed; the collective ramps up at 0.25 /s to 0.7, holds, and
    comes back down at 0.25 /s from 14 s (so the climb brakes)."""
    rows: list[tool.Record] = []
    w, h, c = 0.0, 500.0, 0.0
    for i in range(int(40.0 / _DT)):
        t = i * _DT
        target = 0.7 if t < 14.0 else 0.0
        c += max(-0.25 * _DT, min(0.25 * _DT, target - c))
        w += (cell * c - z_w * w) * _DT
        h += w * _DT
        rows.append(
            {
                "t": t,
                "alt_ref": "agl",
                "alt_goal_m": 500.0 if i < 10 else 600.0,
                "m_agl": h,
                "v_u": w,
                "ck_c": -c,
                "ol_wait_h": clock if 5.0 < t < 10.0 else 1.0,
                "ias": 200.0,
            }
        )
    return rows


def test_the_lift_fit_reads_a_known_loss() -> None:
    """1.16 (2): the fit gives back the lift cell and the lift lost per m/s of vertical speed it
    was made with (card 2's 6.03 and 0.50 m/s^2 per m/s); too few rows give no number."""
    rows = _climb_rows(6.03, 0.50)
    cells = tool.lift_fit(
        [(_num(r, "t"), _num(r, "v_u"), -_num(r, "ck_c")) for r in rows]
    )
    assert cells is not None
    # The slope is a central difference over 8 rows each side, which rounds the collective's
    # corners: the cell reads 1.5 % high on this ramp.
    assert cells[0] == pytest.approx(6.03, abs=0.15)
    assert cells[1] == pytest.approx(0.50, abs=0.02)
    assert tool.lift_fit([(i * _DT, 0.0, 0.0) for i in range(50)]) is None
    # Nothing moving: no number, never a made-up one.
    assert tool.lift_fit([(i * _DT, 0.0, 0.0) for i in range(200)]) is None


def test_inside_for_good_and_the_fastest_movement() -> None:
    """The time from which the height stays inside 2 m to the end (none when outside at the
    end); and a movement read over at least 0.25 s, not row to row."""
    errs = [(0.0, -10.0), (1.0, -3.0), (2.0, 1.0), (3.0, 2.5), (4.0, 1.5), (5.0, 0.2)]
    assert tool._inside_for_good(errs, 0.0) == 3.0
    assert tool._inside_for_good(errs[:4], 0.0) is None
    assert tool._inside_for_good([], 0.0) is None
    # A 0.4 /s ramp logged with a jittered clock: row to row it reads up to 0.72 /s.
    ramp = [(i * _DT + (0.017 if i % 2 else 0.0), 0.4 * i * _DT) for i in range(100)]
    row_to_row = max((b[1] - a[1]) / (b[0] - a[0]) for a, b in itertools.pairwise(ramp))
    assert row_to_row > 0.7
    fastest = tool._fastest(ramp)
    assert fastest == pytest.approx(0.4, abs=0.06)
    assert tool._fastest([(0.0, 0.0), (0.1, 1.0)]) is None


def test_a_height_change_reads_the_collective_the_climb_and_the_lift_it_gave() -> None:
    """1.16 (8)'s read lines, on the synthetic climb: the lowest collective and its fastest
    movement, the largest vertical speed, inside 2 m for good, the lift cell and the lift lost,
    and the lowest height clock."""
    (line,) = tool.change_report(_climb_rows(6.03, 0.50))
    assert line.startswith("height change at t 0.4 s: +100.0 m; past ")
    assert re.search(r"collective lowest \+0\.00, fastest 0\.25 /s", line), line
    found = re.search(r"largest vertical speed ([\d.]+) m/s", line)
    assert found is not None and float(found.group(1)) > 5.0, line
    assert re.search(
        r"lift cell 6\.[01]\d m/s\^2 per 1\.0, lift lost 0\.5\d m/s\^2", line
    )
    assert "height clock lowest 1.00" in line
    assert "the plan drawn for" not in line  # the clock never slowed


def test_the_plan_drawn_for_the_rate_held_is_the_plans_own_generator() -> None:
    """1.16 (6), U81: the time the height plan's own generator takes to stay within 2 m of a
    100 m change with its top rate set to the rate held, against the same generator stepped by
    hand here; at the plan's 8 m/s about the 19.5 s of 1.16 (6); a slower rate takes longer. A change whose clock slowed carries it in its line."""
    lua = shutil.which("luajit") or shutil.which("lua5.1") or shutil.which("lua")
    if lua is None:
        pytest.skip("no Lua interpreter on PATH")
    at8, at5, down = tool.plan_times(
        [(100.0, 8.0, 200.0), (100.0, 4.95, 200.0), (-100.0, 8.0, 200.0)]
    )
    petro = tool._PETROBRAIN_DIR.as_posix()
    hand = subprocess.run(
        [
            lua,
            "-e",
            f"""
local P = dofile("{petro}/flight_profile.lua").PROFILES["Mi-24P"]
local L = dofile("{petro}/flight_law_one.lua")
local limits = {{ vrs_ias_threshold_kmh = 50.0, vrs_max_descent_mps = 4.0,
    vrs_tight_max_descent_mps = 2.0 }}
local row = L.height_plan_row(200.0, limits, P)
row.v_hi = 4.95
local ref, t, last = {{ x = 0.0, v = 0.0, a = 0.0 }}, 0.0, 0.0
for _ = 1, 4000 do
    ref = L.advance_reference(ref, 100.0 - ref.x, 0.0, row, 0.038, 1.0, P.one_law.gen_end_share)
    t = t + 0.038
    if math.abs(100.0 - ref.x) > 2.0 then last = t end
end
print(string.format("%.3f", last))
""",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    assert at5 == pytest.approx(float(hand.stdout), abs=1e-6)
    # The plan alone is inside 2 m at 20.0 s; the aircraft on the toy with no loss at 19.5 s
    # (1.16 (6)), since it passes the goal by 0.3 m where the plan's own end is gentler.
    assert at8 == pytest.approx(20.0, abs=0.3)
    assert down == pytest.approx(at8, abs=0.5)
    assert at5 > at8 + 3.0
    (line,) = tool.change_report(_climb_rows(6.03, 0.50, clock=0.6))
    found = re.search(
        r"the plan drawn for ([\d.]+) m/s: inside 2 m from ([\d.]+) s", line
    )
    assert found is not None, line
    assert "height clock lowest 0.60" in line


# Amendment 8 (plan 1.18 (3), D8-4): the nose against the heading reference per speed change and
# per roll-out, and the trim per hold.


def _turn_rows(nose_off: float, *, trim: float | None = None) -> list[tool.Record]:
    """10 s level at heading 100, a 90 deg turn over 18 s with 20 deg of bank, then 40 s with
    the reference at rest on 190 and the nose `nose_off` deg past it for the first 10 s (back to
    0 over the next 5 s); 10 Hz. A speed goal change at 5 s, 150 to 250 km/h."""
    rows: list[tool.Record] = []
    for i in range(680):
        t = i * 0.1
        if t < 10.0:
            ref, ref_v, bank, off = 100.0, 0.0, 0.0, 0.0
        elif t < 28.0:
            ref, ref_v, bank, off = 100.0 + 5.0 * (t - 10.0), 5.0, 20.0, 0.0
        else:
            ref, ref_v, bank = 190.0, 0.0, 0.0
            off = (
                nose_off if t < 38.0 else max(0.0, nose_off * (1.0 - (t - 38.0) / 5.0))
            )
        row: tool.Record = {
            "t": t,
            "psi": (ref + off) % 360.0,
            "ol_ref_hdg": ref % 360.0,
            "ol_ref_hdg_v": ref_v,
            "bank": bank,
            "speed_goal": 150.0 / 3.6 if t < 5.0 else 250.0 / 3.6,
            "ias": min(250.0, 150.0 + 4.0 * max(0.0, t - 5.0)),
            "pitch": -2.0,
            "a_f": 0.0 if t >= 31.0 else 1.0,
            "v_u": 0.0,
        }
        if trim is not None:
            row["ol_beta_trim"] = trim
        rows.append(row)
    return rows


def test_the_nose_against_the_heading_reference_after_a_roll_out() -> None:
    """1.18 (3), D8-4: per roll-out the nose's largest distance from the heading reference while
    the reference is at rest and the bank under 5 deg (not during the turn, where the bank is
    20 deg), and how long it is more than 1 deg off (card 6 row 1 as flown read 9.27 deg); the
    speed change carries the same reading; a trace without the reference gives none."""
    rows = _turn_rows(8.5)
    assert tool.roll_outs(rows) == [(280, 680)]
    nose = tool.nose_off_reference(rows[280:])
    assert nose is not None
    assert nose[0] == pytest.approx(8.5)
    # Off from 28.0 s until 1 deg is left at 38 + 5 x (7.5 / 8.5) = 42.41 s, counted per row.
    assert nose[1] == pytest.approx(14.5, abs=0.11)
    lines = tool.rest_report(rows)
    assert lines[0].startswith(
        "roll-out at t 28.0 s; nose off the heading reference at most"
    )
    assert "8.50 deg, off by more than 1 deg for 14.5 s" in lines[0]
    (speed,) = [line for line in tool.change_report(rows) if line.startswith("speed")]
    assert "nose off the heading reference at most 8.50 deg" in speed
    assert tool.nose_off_reference([{"t": 0.0, "psi": 10.0, "bank": 0.0}]) is None
    assert tool.roll_outs([{"t": 0.0, "psi": 10.0}]) == []


def test_the_trim_is_read_per_hold() -> None:
    """1.18 (2), (3): a hold is the reference at rest, the bank level, forward acceleration under
    0.15 m/s^2 and vertical speed under 1 m/s for 25 s or more, its first 10 s dropped; per hold
    the trim's mean and range. A trace flown before amendment 8 (no `ol_beta_trim`) gives no hold
    line, and nor does a steady stretch shorter than 25 s."""
    rows = _turn_rows(0.0, trim=-0.4)
    assert tool.holds(rows) == [(410, 680)]
    lines = tool.rest_report(rows)
    assert (
        lines[-1]
        == "hold at t 41.0 s, 27 s at 250 km/h: trim -0.40 deg (-0.40 to -0.40)"
    )
    assert not any(
        line.startswith("hold") for line in tool.rest_report(_turn_rows(0.0))
    )
    assert tool.holds(rows[:500]) == []


def test_the_performance_end_is_read_from_the_laws_own_trace() -> None:
    """1.20 (3), card 9 row 5: rows every 0.5 s; the climb bound at the routine 8 m/s, then 11 m/s
    for 3 s (the ground needing up to 11.5), back to 8; the slowing bound at 0.8 m/s^2, then 1.5
    for 2 s with the speed flown 10 m/s over the goal flown; the sideslip pedal from -0.02 to
    +0.05. A trace without the fields gives no line."""
    rows: list[tool.Record] = []
    for i in range(20):
        t = 0.5 * i
        high = 4 <= i < 10
        slow = 12 <= i < 16
        rows.append(
            {
                "t": t,
                "ol_climb_top": 11.0 if high else 8.0,
                "ol_perf_h": 11.5 if high else 0.0,
                "ol_slow_pace": 1.5 if slow else 0.8,
                "ol_perf_v": 10.0 if slow else 0.0,
                "ol_slip_p": -0.02 + 0.07 * i / 19,
            }
        )
    assert tool.performance_report(rows) == [
        (
            "climb bound for ground: above the routine 8.0 m/s for 3.0 s, largest 11.0 m/s;"
            " the ground needed at most 11.5 m/s"
        ),
        (
            "slowing for ground: above the routine 0.80 m/s^2 for 2.0 s, largest 1.50 m/s^2;"
            " speed flown at most 36 km/h over the speed goal flown"
        ),
        "sideslip pedal (D10-5): -0.020 to +0.050 of pedal",
    ]
    assert tool.performance_report([{"t": 0.0}, {"t": 0.5}]) == []


def test_the_best_climb_speed_is_read_from_the_laws_own_trace() -> None:
    """1.22 D12-12, card 10: rows every 0.5 s; the ground asks 4 m/s, then 11 m/s for 3 s with the
    lift at 1; the open end from 0 to 1. One climb (vertical speed 6 m/s) from t 2 to t 5 s, the
    collective at its top (ck_c -0.97) under 125 km/h from t 2 to t 3.5 s and at 130 km/h after,
    the pedal at most 0.64 either way; the vertical speed under 3 m/s elsewhere. A trace without
    the fields gives the climb only."""
    rows: list[tool.Record] = []
    for i in range(20):
        t = 0.5 * i
        lifted = 4 <= i < 10
        climbing = 4 <= i <= 10
        rows.append(
            {
                "t": t,
                "ol_lift_w": 11.0 if lifted else 4.0,
                "ol_lift": 1.0 if lifted else 0.0,
                "ol_open": min(1.0, i / 10),
                "v_u": 6.0 if climbing else 1.0,
                "ck_c": -0.97 if climbing else -0.5,
                "ias": 110.0 if i < 7 else 130.0,
                "ck_y": -0.64 if i == 8 else 0.2,
            }
        )
    climb = "climb t 2.0 to 5.0 s (110 to 130 km/h): collective within 0.05 of its top under 125"
    assert tool.best_climb_report(rows) == [
        (
            "speed lift (D12-10): lift above 0 for 3.0 s, largest 1.00; the ground asked at most"
            " 11.0 m/s at the commanded speed"
        ),
        "climb open end (D12-11): 0.00 to 1.00",
        climb + " km/h for 1.5 s; pedal at most 0.64",
    ]
    bare = [{k: v for k, v in r.items() if not k.startswith("ol_")} for r in rows]
    assert tool.best_climb_report(bare) == [
        climb + " km/h for 1.5 s; pedal at most 0.64"
    ]


def test_the_speed_goal_flown_is_read_from_the_laws_own_trace() -> None:
    """1.23 D13-2, card 11: a take at 290 km/h, rows every 0.5 s, the speed goal flown 77.7778
    m/s (280 km/h) throughout while the speed comes down from 290 km/h. A trace without the field
    gives no line."""
    rows: list[tool.Record] = [
        {"t": 0.5 * i, "ol_goal_spd": 280.0 / 3.6, "ias": 290.0 - i} for i in range(11)
    ]
    assert tool.speed_goal_report(rows) == [
        "speed goal flown (D13-2): 280.0 to 280.0 km/h; speed flown at most 290.0 km/h"
    ]
    bare = [{k: v for k, v in r.items() if k != "ol_goal_spd"} for r in rows]
    assert tool.speed_goal_report(bare) == []


def test_the_slow_flight_fields_are_read_from_the_laws_own_trace() -> None:
    """1.25 D14-12, card 12: a hover, rows every 0.5 s, λ 0, right pedal left from 0.12 down to
    0.02, the pedal line from 0.28 /s down to -0.12 (under the full pace throughout, 5 s), the
    speed-up clock to 0.9 s, the drift hold at 0.3 m/s^2. A trace without `ol_lam` gives no line."""
    rows: list[tool.Record] = [
        {
            "t": 0.5 * i,
            "ol_lam": 0.0,
            "ol_ped_left": 0.12 - 0.01 * i,
            "ol_line_ped": 4.0 * (0.12 - 0.01 * i - 0.05),
            "ol_yaw_star": -2.0 if i == 3 else 1.0,
            "ol_yaw_out": 0.09 * i,
            "ol_drift": -0.3,
        }
        for i in range(11)
    ]
    assert tool.slow_flight_report(rows) == [
        (
            "slow flight (D14-12): lambda 0.00 to 0.00; pedal left at least 0.020;"
            " pedal line at least -0.120 /s, under the full pace 5.0 s;"
            " wanted yaw rate at most 2.0 deg/s; speed-up clock at most 0.90 s;"
            " drift hold at most 0.30 m/s^2"
        )
    ]
    assert tool.slow_flight_report([{"t": 0.0, "ol_ped_left": 0.1}]) == []


def test_the_sideslip_at_rest_in_use_is_read_beside_the_learnt_one() -> None:
    """1.26 D15-7, card 12 B1: `ol_beta_use` from 18.8 deg (80 km/h) down to 5.3 deg (40 km/h)
    beside the learnt 18.8 deg throughout. A trace without `ol_beta_use` gives no line."""
    rows: list[tool.Record] = [
        {"t": 0.5 * i, "ol_beta_use": 18.8 - 1.35 * i, "ol_beta_rest": 18.8}
        for i in range(11)
    ]
    assert tool.beta_use_report(rows) == [
        "sideslip at rest in use (D15-6): 5.3 to 18.8 deg; learnt 18.8 to 18.8 deg"
    ]
    assert tool.beta_use_report([{"t": 0.0, "ol_beta_rest": 18.8}]) == []


def _leg_rows(*, with_ground_field: bool) -> list[tool.Record]:
    """A recorded leg at 200 km/h (55.6 m/s), "altitude 100" held level at 200 m of sea-level
    height over flat ground at 100 m that rises 30 m between 3000 m and 3300 m (the 30 m rise of
    sortie 14), rows at 2 per second; the law's own ground field `ol_ground` in the trace or not
    (the ground then from the sea-level height less the radar height)."""
    v = 200.0 / 3.6
    rows: list[tool.Record] = []
    for i in range(160):
        t = i / 2.0
        x = v * t
        ground = 100.0 + 30.0 * min(max((x - 3000.0) / 300.0, 0.0), 1.0)
        row: tool.Record = {
            "t": t,
            "vg": v,
            "m_alt": 200.0,
            "m_agl": 200.0 - ground,
            "vec_u": 0.0,
            "alt_goal_m": 100.0,
            "eng40": 92.0 / 110.0,
            "eng41": 92.0 / 110.0,
            "ol_gline": ground,
            "ol_tf": "hold",
        }
        if with_ground_field:
            row["ol_ground"] = ground
        rows.append(row)
    return rows


@pytest.mark.parametrize("with_ground_field", [True, False])
def test_be_a_recorded_leg_replays_through_the_ground_functions(
    with_ground_field: bool,
) -> None:
    """(be), plan 1.19 (5): the recorded leg read ahead and replayed through the one law's own
    ground line, mode, need ahead and speed allowed. On the 30 m rise the replayed line rises before
    the ground under him does (the top, 3300 m, enters it 30 / 4 + 2 = 9.5 s or 528 m away, at
    2772 m; the ground rises from 3000 m) and is the high ground once over it; the mode goes to
    follow and back to hold; the need ahead is zero on the flat (100 m over the ground, the floor
    line 45 m) and the speed allowed has no bound there. Past the recording's end nothing is read
    ahead and the line is the ground under him. The same from the radar height when the trace has
    no `ol_ground`."""
    if tool._lua_executable() is None:
        pytest.skip("no Lua interpreter on PATH")
    rows = _leg_rows(with_ground_field=with_ground_field)
    steps = tool.run_ground(rows)
    assert len(steps) == len(rows)
    by_t = {s.t: s for s in steps}
    x = [200.0 / 3.6 * s.t for s in steps]
    flat = [s for s, xi in zip(steps, x, strict=True) if xi < 2000.0]
    assert all(s.line == pytest.approx(100.0) for s in flat)
    assert all(s.need == 0.0 for s in flat)
    assert all(s.allowed is None for s in flat)
    assert all(s.mode == "hold" for s in flat)
    before = [s for s, xi in zip(steps, x, strict=True) if 2500.0 <= xi < 3000.0]
    assert any(s.line is not None and s.line > 100.5 for s in before)
    over = [s for s, xi in zip(steps, x, strict=True) if 3300.0 <= xi < 7000.0]
    assert all(s.line == pytest.approx(130.0) for s in over)
    assert any(s.mode == "follow" for s in before)
    assert by_t[79.5].mode == "hold"
    assert by_t[79.5].line == pytest.approx(130.0)
    assert all(s.allowed is None or 0.0 < s.allowed < 1e4 for s in steps)
    report = tool.ground_report(rows, steps)
    assert report[0].startswith("ground replay, the recorded leg read ahead:")
    assert any(
        line.startswith("hold-follow switches: replayed 2, flown 0") for line in report
    )
    assert any("lowest height above ground flown: 70.0 m" in line for line in report)


def test_be_the_report_takes_the_ground_flag(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """(be): `--ground` adds the ground replay to the report of a text trace."""
    if tool._lua_executable() is None:
        pytest.skip("no Lua interpreter on PATH")
    trace = tmp_path / "trace.log"
    trace.write_text(
        "\n".join(
            " ".join(f"{k}={v}" for k, v in row.items())
            for row in _leg_rows(with_ground_field=True)
        )
        + "\n",
        encoding="utf-8",
    )
    assert tool.main([str(trace), "--ground"]) == 0
    assert "ground replay, the recorded leg read ahead:" in capsys.readouterr().out
