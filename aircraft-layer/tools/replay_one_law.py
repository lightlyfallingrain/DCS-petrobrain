"""BL-B154 replay tool (`plans/flight-law-one-law/plan.md`, section 6, "For the build").

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the traces read here
are logs of the simulated Mi-24P that the player's AI copilot flies.

Reads one or more flight traces and reports, offline and read-only. A trace is either the
module's own text trace (`Logs\\aircraft_layer_flight_trace.log`, written while
`Scripts\\aircraft_layer_flight_debug.flag` is present; `label=value` lines) or a debug flight's
JSON lines (`trace.jsonl`; rows with `"kind": "trace"` or no `kind` at all):

- **timing**: the estimator step, the DCS frame time and the frame rate (`fdt=`, `nfr=`);
- **written steps**, from the written-step aid (`sa_axis`/`sa_off`) or the debug API
  (`dbg_axis`/`dbg_off`): for each step, the delay from the written step to the cockpit (`ck_*`)
  and to the acceleration that follows (`qd`/`pd`/`rd`/`au_lift`), and the step's measured
  effect beside the effect matrix's cell at that speed, load, bank and nose -- the go criteria,
  "effect within 0.7 to 1.5 of the matrix" and "total delay under 0.2 s". A debug API step is
  dated from the row where the written command (`out_*`) changes: `dbg_off` shows one row
  earlier;
- **the references**, when the one law's own `ol_*` reference fields are in the trace: how often
  each reference's clock was slowed or stopped, how far the steered heading stood off the nose,
  and the sideslip at rest;
- **height and speed changes**: for each change of `alt_goal_m` or `speed_goal`, how far past
  the goal and back through it; for a height change the lift row's delivery, achieved over asked
  upward acceleration and how late (`ol_a_u`); for a speed change the lowest nose, its early nod
  and its reversals by more than 2 deg;
- **the nose against the heading reference**: per speed change and per roll-out, its largest
  distance while the reference is at rest and the bank under 5 deg, and how long it is more than
  1 deg off; per hold, the sideslip at rest's trim (`ol_beta_trim`);
- **the performance end**: how long and how far the climb bound and the slowing pace for ground
  stood above their routine ends, and the sideslip pedal's range;
- **the best-climb speed**: the ground's ask at the commanded speed, the lift and the climb's
  open end (`ol_lift_w`, `ol_lift`, `ol_open`), and per climb (vertical speed over 3 m/s) the
  seconds with the collective within 0.05 of its top under 125 km/h and the pedal's largest
  deflection;
- **the speed goal flown**: `ol_goal_spd`'s range in km/h beside the highest speed flown;
- **slow flight**: λ's range (`ol_lam`), right pedal left's lowest (`ol_ped_left`), the pedal
  line's lowest and the seconds it was under the full pace (`ol_line_ped`), the largest wanted
  yaw rate (`ol_yaw_star`), the speed-up clock's largest (`ol_yaw_out`) and the drift hold's
  largest ask (`ol_drift`);
- **the sideslip at rest in use**: `ol_beta_use`'s range beside the learnt `ol_beta_rest`'s;
- **movements by size** (`--movements`): each control's movements in the run definition of the
  architect's `stickpace.py`, to read beside the pilot's movement table in the plan;
- **the ground** (`--ground`): the recorded leg (the ground under the aircraft, the law's own
  `ol_ground` or the sea-level height less the radar height, by distance flown) read 200 m to
  1000 m ahead of each row and replayed through the one law's ground line, its mode (the plan
  taken as arrived), the floor's need ahead and the speed the ground allows, beside what the
  law's own trace carries (`ol_gline`, `ol_tf`, `ol_need_ahead`, `ol_v_allow`);
- **the one law, one step ahead** (`--law`): `flight_law_one.update` stepped over every logged
  step with a readable speed, in a Lua interpreter, with the estimator's added signals
  computed from the trace by `flight_signals.lua`. Per control, the movement it would ask beside
  what was flown; control left, the pace, the line that bounds the collective, and any
  hand-back. One step ahead only: the logged aircraft did not fly what the law asks, so this is
  not a simulation.

A report whose trace fields are absent (a trace from an older build) gives no line.

Not part of the test suite's inputs: the logs are not in the repository. Standard library only,
like the rest of `aircraft-layer`; `--law` needs `luajit` (or `lua5.1`/`lua`) on `PATH`.

    python tools/replay_one_law.py TRACE [TRACE ...] [--movements] [--law] [--ground]
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import re
import shutil
import statistics
import subprocess
import sys
import tempfile
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

Record = dict[str, float | str | None]

_TOKEN = re.compile(r"(\S+?)=(\S*)")

_PETROBRAIN_DIR = Path(__file__).resolve().parent.parent / "dcs-export" / "Petrobrain"

#: Effect matrix, plan section 1.7 with the lift cell, per 1.0 of control.
#: The law's own values are in `flight_profile.lua`'s `one_law` block; this tool reads no Lua for
#: its step report, so `tests/test_replay_one_law_tool.py` holds the two equal.
_A_P, _B_P = 29.0, 30.0  # pitch: hub part, lift part per g, deg/s^2
_A_R, _B_R = 60.0, 92.0  # roll
_K_V = (
    (50.0, 1.07),
    (100.0, 1.05),
    (150.0, 1.02),
    (200.0, 0.99),
    (250.0, 0.92),
    (275.0, 0.89),
)
_PEDAL = ((50.0, -47.0), (100.0, -31.0), (150.0, -27.0), (200.0, -18.0), (250.0, -21.0))
_LIFT = (
    6.5  # collective to upward acceleration, m/s^2, level; times cos(bank) * cos(nose)
)
_LIFT_COS_MIN = 0.5
_LOAD_BOUND = (0.5, 2.0)  # g, as the law bounds it before a cell

#: Per stepped axis: the cockpit field (command domain) and the response field.
_AXIS_FIELDS = {
    "pitch": ("ck_p", "qd"),
    "roll": ("ck_r", "pd"),
    "pedals": ("ck_y", "rd"),
    "collective": ("ck_c", "au_lift"),
}

#: Windows around a written step, seconds after it starts (before it, for the baseline).
_BASELINE_S = 0.3
_CONTROL_WINDOW = (0.10, 0.40)
_RESPONSE_WINDOW = (0.15, 0.45)
_DELAY_SEARCH_S = 0.6


def _value(text: str) -> float | str | None:
    if text == "nil":
        return None
    try:
        number = float(text)
    except ValueError:
        return text
    return number if math.isfinite(number) else None


def _json_value(value: object) -> float | str | None:
    if value is None or isinstance(value, bool):
        return None if value is None else str(value).lower()
    if isinstance(value, int | float):
        number = float(value)
        return number if math.isfinite(number) else None
    if isinstance(value, str):
        return _value(value)
    return None


def parse_line(line: str) -> Record | None:
    """One trace line as `{label: value}`; numbers as floats, `nil` and non-finite as None. A
    JSON line is a trace row when its `kind` is `trace` or absent (flight 2's `trace.jsonl`)."""
    if line.startswith("{"):
        try:
            row = json.loads(line)
        except ValueError:
            return None
        if not isinstance(row, dict) or row.get("kind", "trace") != "trace":
            return None
        return {str(k): _json_value(v) for k, v in row.items() if k != "kind"}
    if not line.startswith("t="):
        return None
    return {label: _value(text) for label, text in _TOKEN.findall(line)}


def parse_trace(lines: Iterable[str]) -> list[Record]:
    records = []
    for line in lines:
        record = parse_line(line)
        if record is not None and isinstance(record.get("t"), float):
            records.append(record)
    return records


def num(record: Record, label: str) -> float | None:
    value = record.get(label)
    return value if isinstance(value, float) else None


def sessions(records: Sequence[Record], gap_s: float = 1.0) -> list[list[Record]]:
    """Splits where model time goes back (a new mission) or jumps (a pause)."""
    out: list[list[Record]] = []
    for record in records:
        t = num(record, "t")
        assert t is not None
        if out:
            last = num(out[-1][-1], "t")
            assert last is not None
            if t < last or t - last > gap_s:
                out.append([])
        else:
            out.append([])
        out[-1].append(record)
    return out


def _percentiles(values: Sequence[float], points: Sequence[float]) -> list[float]:
    ordered = sorted(values)
    result = []
    for p in points:
        k = (len(ordered) - 1) * p
        lo, hi = math.floor(k), math.ceil(k)
        result.append(ordered[lo] + (ordered[hi] - ordered[lo]) * (k - lo))
    return result


@dataclass(frozen=True)
class Timing:
    steps: int
    step_dt_median_s: float
    step_dt_p95_s: float
    frame_dt_median_s: float | None
    frame_dt_p95_s: float | None
    frame_rate_median_hz: float | None


def timing(records: Sequence[Record]) -> Timing:
    times = [num(r, "t") for r in records]
    step_dts = [
        b - a for a, b in itertools.pairwise(times) if a is not None and b is not None
    ]
    step_dts = [d for d in step_dts if 0.0 < d < 1.0]
    if not step_dts:
        raise ValueError("fewer than two trace lines in one session")
    step_med, step_p95 = _percentiles(step_dts, (0.5, 0.95))
    frame_dts = [d for r in records if (d := num(r, "fdt")) is not None and d > 0.0]
    rates = []
    for prev, cur in itertools.pairwise(records):
        nfr, t0, t1 = num(cur, "nfr"), num(prev, "t"), num(cur, "t")
        if (
            nfr is not None
            and t0 is not None
            and t1 is not None
            and 0.0 < t1 - t0 < 1.0
        ):
            rates.append(nfr / (t1 - t0))
    frame_med = frame_p95 = rate_med = None
    if frame_dts:
        frame_med, frame_p95 = _percentiles(frame_dts, (0.5, 0.95))
    if rates:
        rate_med = statistics.median(rates)
    return Timing(len(records), step_med, step_p95, frame_med, frame_p95, rate_med)


def _interp(table: Sequence[tuple[float, float]], x: float) -> float:
    if x <= table[0][0]:
        return table[0][1]
    for (x0, y0), (x1, y1) in itertools.pairwise(table):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return table[-1][1]


def matrix_cell(
    axis: str,
    ias_kmh: float,
    load_g: float | None,
    bank_deg: float = 0.0,
    nose_deg: float = 0.0,
) -> float | None:
    """The matrix's main cell for `axis` at this speed and load (plan 1.7), the lift cell at
    this bank and nose; None for a cyclic cell without a load."""
    if axis in ("pitch", "roll"):
        if load_g is None:
            return None
        n = min(max(load_g, _LOAD_BOUND[0]), _LOAD_BOUND[1])
        if axis == "pitch":
            return _interp(_K_V, ias_kmh) * (_A_P + _B_P * n)
        return _A_R + _B_R * n
    if axis == "pedals":
        return _interp(_PEDAL, ias_kmh)
    if axis == "collective":
        cosines = math.cos(math.radians(bank_deg)) * math.cos(math.radians(nose_deg))
        return _LIFT * max(cosines, _LIFT_COS_MIN)
    raise ValueError(f"unknown axis {axis!r}")


@dataclass(frozen=True)
class StepEvent:
    index: int
    t: float
    axis: str
    size: float


#: Where a written step is announced: the written-step aid, then the debug API. `True` when the
#: step is dated from the row where the written command changes, not the announcing row.
_STEP_SOURCES = (("sa_axis", "sa_off", False), ("dbg_axis", "dbg_off", True))

#: How many rows after the announcing row the written command is looked for (the debug API's
#: step shows one row early).
_WRITE_SEARCH_ROWS = 3


def _write_row(records: Sequence[Record], i: int, axis: str) -> int:
    """The first row from `i` on where the written command of `axis` (`out_<axis>`) changes;
    the next row when none does within `_WRITE_SEARCH_ROWS`."""
    label = "out_" + axis
    before = num(records[i - 1], label) if i > 0 else None
    for k in range(i, min(i + _WRITE_SEARCH_ROWS + 1, len(records))):
        value = num(records[k], label)
        if value is not None and before is not None and value != before:
            return k
    return min(i + 1, len(records) - 1)


def step_events(records: Sequence[Record]) -> list[StepEvent]:
    """Each written step, at its first trace line with a step on; a debug API step at the row
    where its written command changes."""
    events = []
    for axis_label, off_label, by_write in _STEP_SOURCES:
        previous: tuple[object, object] = (None, None)
        for i, record in enumerate(records):
            axis, size = record.get(axis_label), num(record, off_label)
            current = (axis, size)
            stepping = (
                isinstance(axis, str) and axis in _AXIS_FIELDS and size is not None
            )
            if stepping and current != previous:
                assert isinstance(axis, str) and size is not None
                k = _write_row(records, i, axis) if by_write else i
                t = num(records[k], "t")
                assert t is not None
                events.append(StepEvent(k, t, axis, size))
            previous = current
    events.sort(key=lambda event: event.t)
    return events


def _mean(
    records: Sequence[Record], label: str, t_from: float, t_to: float
) -> float | None:
    values = [
        v
        for r in records
        if (t := num(r, "t")) is not None
        and t_from <= t < t_to
        and (v := num(r, label)) is not None
    ]
    return statistics.fmean(values) if values else None


def _first_reach(
    records: Sequence[Record], label: str, t0: float, base: float, threshold: float
) -> float | None:
    for r in records:
        t, v = num(r, "t"), num(r, label)
        if t is None or v is None or t < t0 or t > t0 + _DELAY_SEARCH_S:
            continue
        if abs(v - base) >= threshold:
            return t - t0
    return None


@dataclass(frozen=True)
class StepResult:
    event: StepEvent
    ias_kmh: float | None
    load_g: float | None
    cockpit_delay_s: float | None
    response_delay_s: float | None
    effect: float | None
    cell: float | None

    @property
    def ratio(self) -> float | None:
        if self.effect is None or self.cell is None or self.cell == 0.0:
            return None
        return abs(self.effect) / abs(self.cell)


def measure_step(records: Sequence[Record], event: StepEvent) -> StepResult:
    """Delay and first effect of one written step. The law keeps flying under the step, so the
    effect is taken against the cockpit's own change in the same window, not the step's size."""
    ctl_label, resp_label = _AXIS_FIELDS[event.axis]
    t0 = event.t
    ctl_base = _mean(records, ctl_label, t0 - _BASELINE_S, t0)
    resp_base = _mean(records, resp_label, t0 - _BASELINE_S, t0)
    ias = _mean(records, "m_ias", t0 - _BASELINE_S, t0 + 0.01)
    ias_kmh = ias * 3.6 if ias is not None else None
    load = _mean(records, "n_hat", t0 - _BASELINE_S, t0 + 0.01)

    cockpit_delay = response_delay = effect = None
    if ctl_base is not None:
        cockpit_delay = _first_reach(
            records, ctl_label, t0, ctl_base, 0.5 * abs(event.size)
        )
    if resp_base is not None:
        peak = 0.0
        for r in records:
            t, v = num(r, "t"), num(r, resp_label)
            if t is not None and v is not None and t0 <= t <= t0 + _DELAY_SEARCH_S:
                peak = max(peak, abs(v - resp_base))
        if peak > 0.0:
            response_delay = _first_reach(
                records, resp_label, t0, resp_base, 0.5 * peak
            )
    ctl = _mean(records, ctl_label, t0 + _CONTROL_WINDOW[0], t0 + _CONTROL_WINDOW[1])
    resp = _mean(
        records, resp_label, t0 + _RESPONSE_WINDOW[0], t0 + _RESPONSE_WINDOW[1]
    )
    if None not in (ctl, ctl_base, resp, resp_base):
        assert ctl is not None and ctl_base is not None and resp is not None
        assert resp_base is not None
        d_ctl = ctl - ctl_base
        if abs(d_ctl) >= 0.25 * abs(event.size):
            effect = (resp - resp_base) / d_ctl
    bank = _mean(records, "bank", t0 - _BASELINE_S, t0 + 0.01) or 0.0
    nose = _mean(records, "pitch", t0 - _BASELINE_S, t0 + 0.01) or 0.0
    cell = (
        matrix_cell(event.axis, ias_kmh, load, bank, nose)
        if ias_kmh is not None
        else None
    )
    return StepResult(event, ias_kmh, load, cockpit_delay, response_delay, effect, cell)


@dataclass(frozen=True)
class Movement:
    size: float
    duration_s: float
    peak_rate: float
    average_rate: float


def movements(records: Sequence[Record], label: str) -> list[Movement]:
    """One control's movements, the run definition of the architect's `stickpace.py`: a run of
    steps moving one way (at least 1e-4 per step), allowed up to two still steps inside it, broken
    by a gap of 0.1 s or more; kept when it moves 0.005 or more."""
    pts = [
        (t, x)
        for r in records
        if (t := num(r, "t")) is not None and (x := num(r, label)) is not None
    ]
    out = []
    n = len(pts) - 1
    i = 0
    while i < n:
        dx = pts[i + 1][1] - pts[i][1]
        if abs(dx) < 1e-4:
            i += 1
            continue
        sign = 1.0 if dx > 0 else -1.0
        j, still = i, 0
        while j + 1 < n and pts[j + 2][0] - pts[j + 1][0] < 0.1:
            step = pts[j + 2][1] - pts[j + 1][1]
            if abs(step) >= 1e-4 and math.copysign(1.0, step) == sign:
                j, still = j + 1, 0
            elif abs(step) < 1e-4 and still < 2:
                j, still = j + 1, still + 1
            else:
                break
        j -= still
        size = abs(pts[j + 1][1] - pts[i][1])
        duration = pts[j + 1][0] - pts[i][0]
        if size >= 0.005 and duration > 0.0:
            peak = max(
                abs(pts[k + 1][1] - pts[k][1]) / (pts[k + 1][0] - pts[k][0])
                for k in range(i, j + 1)
                if pts[k + 1][0] > pts[k][0]
            )
            out.append(Movement(size, duration, peak, size / duration))
        i = j + 1
    return out


_SIZE_BINS = (
    (0.005, 0.02),
    (0.02, 0.05),
    (0.05, 0.1),
    (0.1, 0.2),
    (0.2, 0.4),
    (0.4, 2.1),
)


def movement_table(moves: Sequence[Movement]) -> list[str]:
    rows = [
        "size | n | duration s median | peak rate /s median, 90th | average rate /s median"
    ]
    for lo, hi in _SIZE_BINS:
        sel = [m for m in moves if lo <= m.size < hi]
        if len(sel) > 3:
            peaks = [m.peak_rate for m in sel]
            rows.append(
                f"{lo}-{hi} | {len(sel)} | {statistics.median(m.duration_s for m in sel):.2f}"
                f" | {statistics.median(peaks):.2f}, {_percentiles(peaks, (0.9,))[0]:.2f}"
                f" | {statistics.median(m.average_rate for m in sel):.2f}"
            )
    if moves:
        share = sum(1 for m in moves if m.size < 0.05) / len(moves)
        rows.append(f"share of movements under 0.05: {share * 100:.0f} %")
    return rows


def _fmt(value: float | None, spec: str) -> str:
    return "-" if value is None else format(value, spec)


def _ms(seconds: float | None) -> float | None:
    return None if seconds is None else seconds * 1000.0


# ---------------------------------------------------------------------------------------------
# The one law, one step ahead (`--law`)
# ---------------------------------------------------------------------------------------------

#: Fields sent to the Lua replay per row, in this order; `n` when missing.
_LAW_FIELDS = (
    "t",
    "pitch",
    "bank",
    "psi",
    "v_n",
    "v_e",
    "m_ias",
    "ias",
    "vg",
    "m_tas",
    "vec_u",
    "v_u",
    "m_agl",
    "h_m",
    "m_alt",
    "qb",
    "pb",
    "rb",
    "thetadot",
    "phidot",
    "psidot",
    "a_f",
    "a_r",
    "a_u",
    "phi_bar",
    "ball",
    "aoss",
    "au_y",
    "aoa",
    "rot42",
    "eng40",
    "eng41",
    "ck_p",
    "ck_r",
    "ck_c",
    "ck_y",
    "seat_p",
    "seat_r",
    "seat_c",
    "seat_y",
    "rpm",
    "eng",
    "tq",
    "tq_lamp",
)

#: Seat cockpit args (pitch, roll, collective, pedals), by aircraft, and the command-domain
#: affine of each (`flight_control.lua`'s `SEAT_ARGS`/`SIGN`/`AXIS_SCALE`/`AXIS_OFFSET`):
#: `command = scale * argument + offset`. The Mi-24P's four axes are a bare sign (offset 0); the
#: Mi-8's collective is the affine `command = 1 - 2 * argument` (BL-21 stage 2f, point 2) -- one
#: measured set only, reused for both seats there (`profiles/mi-8mt.lua`'s own comment).
_SEAT_ARGS_BY_AIRCRAFT = {
    "Mi-24P": {
        "pilot": ("a1100", "a1101", "a1102", "a1103"),
        "operator": ("a1110", "a1111", "a1112", "a1113"),
    },
    "Mi-8MT": {
        "pilot": ("a180", "a181", "a191", "a266"),
        "operator": ("a180", "a181", "a191", "a266"),
    },
    "SA342": {
        "pilot": ("a74", "a71", "a104", "a266"),
        "operator": ("a74", "a71", "a104", "a266"),
    },
}
_SEAT_SCALE_BY_AIRCRAFT = {
    "Mi-24P": (1.0, 1.0, -1.0, -1.0),
    "Mi-8MT": (1.0, 1.0, -2.0, -1.0),
    "SA342": (-1.0, 1.0, -2.0, 1.0),
}
_SEAT_OFFSET_BY_AIRCRAFT = {
    "Mi-24P": (0.0, 0.0, 0.0, 0.0),
    "Mi-8MT": (0.0, 0.0, 1.0, 0.0),
    "SA342": (0.0, 0.0, 1.0, 0.0),
}
#: Aircraft whose rotor and engine gauges are not the Mi helicopters' arguments 42, 40 and 41: the
#: trace's own percentages (`rpm`, `eng`) are replayed, since the raw arguments are something else.
_OWN_GAUGES = frozenset({"SA342"})
_OUT_LABELS = ("out_pitch", "out_roll", "out_collective", "out_pedals")


#: What both Lua drivers start with: the profile, the law and `flight_control.lua`'s startup
#: `fc_limits`, the values a take flies with. `aircraft` keys `flight_profile.lua`'s
#: `PROFILES` table (BL-21 stage 2f: `--aircraft`, default "Mi-24P").
def _lua_head(aircraft: str) -> str:
    return (
        r"""
local dir = arg[1]
local P = dofile(dir .. "/flight_profile.lua").PROFILES["""
        + repr(aircraft).replace("'", '"')
        + r"""]
local L = dofile(dir .. "/flight_law_one.lua")
local LIMITS = {
    takeover_level_bank_deg = 5.0, floor_agl_m = 50.0, max_ias_kmh = 280.0,
    max_turn_bank_deg = 20.0, speed_band_frac = 0.10, alt_band_frac = 0.10,
    alt_band_min_m = 10.0, heading_band_deg = 5.0,
    retreating_blade_stall_ias_kmh = 335.0, vrs_ias_threshold_kmh = 50.0,
    vrs_max_descent_mps = 4.0, vrs_tight_max_descent_mps = 2.0,
}
"""
    )


def _law_driver(aircraft: str) -> str:
    return (
        _lua_head(aircraft)
        + r"""
local S = dofile(dir .. "/flight_signals.lua")
local CFG = P.one_law
local OWN_GAUGES = """
        + ("true" if aircraft in _OWN_GAUGES else "false")
        + r"""
local NAMES = {}
for name in string.gmatch(arg[2], "[^,]+") do NAMES[#NAMES + 1] = name end
local function finite(v) return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge end
local function fmt(v) return finite(v) and string.format("%.5f", v) or "n" end
local sig = S.new()
local last_t, rows = nil, 0
local carry, prev_m, prev_cmd = nil, nil, nil
local CARRIED = { "pace", "slack", "x_c", "exp_hist", "exp_overlay", "want", "omega_star", "hb_yaw_s" }
for line in io.lines() do
    local r, i = {}, 0
    for tok in string.gmatch(line, "%S+") do
        i = i + 1
        r[NAMES[i]] = (tok ~= "n") and tonumber(tok) or nil
    end
    local t = r.t
    if last_t ~= nil and (t < last_t or t - last_t > 1.0) then
        sig, rows, carry, prev_m = S.new(), 0, nil, nil
    end
    local dt = last_t and (t - last_t) or nil
    last_t = t
    rows = rows + 1
    local th, ph = r.pitch, r.bank
    local q, p, rr = r.qb, r.pb, r.rb
    if q == nil and r.thetadot and r.phidot and r.psidot and th and ph then
        local ct, st, cp, sp = math.cos(math.rad(th)), math.sin(math.rad(th)), math.cos(math.rad(ph)), math.sin(math.rad(ph))
        q = r.thetadot * cp + r.psidot * sp * ct
        p = r.phidot - r.psidot * st
        rr = r.psidot * cp * ct - r.thetadot * sp
    end
    local eng = nil
    if r.eng40 and r.eng41 then eng = math.min(r.eng40, r.eng41) * 110.0 end
    local rotor = r.rot42 and r.rot42 * 110.0
    if OWN_GAUGES then rotor, eng = r.rpm, r.eng end
    local raw = {
        ang_ok = q ~= nil and p ~= nil and rr ~= nil, q_deg_s = q, p_deg_s = p, r_deg_s = rr,
        vec_u = r.vec_u or r.v_u, accel_units_y = r.au_y, aoa = r.aoa,
        rotor_rpm_pct = rotor, rotor_rpm_valid = rotor ~= nil,
        engine_rpm_pct = eng, engine_rpm_valid = eng ~= nil,
        ctl_pitch = r.ck_p or r.seat_p, ctl_roll = r.ck_r or r.seat_r,
        ctl_collective = r.ck_c or r.seat_c, ctl_pedals = r.ck_y or r.seat_y,
        torque_pct = r.tq, torque_lamp = r.tq_lamp,
    }
    S.sample(sig, t, raw, CFG)
    local ias = r.m_ias or (r.ias and r.ias / 3.6) or r.vg
    local psi = r.psi
    if psi == nil and r.v_n and r.v_e then psi = math.deg(math.atan2(r.v_e, r.v_n)) % 360.0 end
    local m = {
        pitch_deg = th, bank_deg = ph, psi_deg = psi, ias_mps = ias, v_t_mps = r.m_tas or ias,
        w_mps = r.vec_u or r.v_u, h_m = r.m_agl or r.h_m, asl_m = r.m_alt, asl_valid = r.m_alt ~= nil,
        ias_valid = ias ~= nil, bank_valid = ph ~= nil, q_deg_s = q, p_deg_s = p, r_deg_s = rr,
        a_f = r.a_f, a_r = r.a_r, a_u = r.a_u, theta_dot_deg_s = r.thetadot, phi_dot_deg_s = r.phidot,
        psi_dot_deg_s = r.psidot, phi_bar = r.phi_bar or ph, ball = r.ball, sig = sig,
        sideslip_deg = r.aoss, sideslip_valid = r.aoss ~= nil,
    }
    -- One step ahead: each step is a take on the previous row (references and goals at what
    -- was flown, the command at the cockpit), carrying the law's slow state (pace, slack, the
    -- lagged collective and the expected stick, the wanted rates, the yaw-rate count), then one
    -- update on this row. So the movement asked is the law's answer to the flown state, not to
    -- goals of its own that the logged aircraft never had.
    local has_ias = ias ~= nil
    local ctl = sig.ctl or {}
    local ready = rows > 12 and ctl.pitch and ctl.roll and ctl.collective and ctl.pedals and th and ph
    if has_ias and ready and prev_m ~= nil and dt ~= nil and dt > 0 then
        local st = L.init_at_take(prev_m, LIMITS, prev_cmd, nil, P)
        if carry ~= nil then
            for _, k in ipairs(CARRIED) do st[k] = carry[k] end
        end
        st = L.update(st, dt, m, LIMITS, P)
        carry = st
        local c = st.cmd
        print(string.format("%.3f %s %s %s %s %s %s %s %s %s %s %s %s %s",
            t, fmt(st.left), fmt(st.pace), tostring(st.lim_reason), fmt(st.up_rate),
            tostring(st.handback_reason or "-"), fmt(c.s), fmt(c.l), fmt(c.c), fmt(c.d),
            fmt(ctl.pitch), fmt(ctl.roll), fmt(ctl.collective and -ctl.collective),
            fmt(ctl.pedals and -ctl.pedals)))
    elseif not has_ias then
        carry = nil
    end
    if ready then
        prev_m = {}
        for k, v in pairs(m) do prev_m[k] = v end
        prev_cmd = { pitch = ctl.pitch, roll = ctl.roll, collective = -ctl.collective, pedals = ctl.pedals }
    else
        prev_m = nil
    end
end
"""
    )


def _lua_executable() -> str | None:
    for tool in ("luajit", "lua5.1", "lua"):
        found = shutil.which(tool)
        if found:
            return found
    return None


def _flown_seat(session: Sequence[Record], aircraft: str = "Mi-24P") -> str:
    """The seat whose cockpit args match the written command best (`out_*`); the pilot's when
    nothing was written."""
    seat_args = _SEAT_ARGS_BY_AIRCRAFT[aircraft]
    scale = _SEAT_SCALE_BY_AIRCRAFT[aircraft]
    offset = _SEAT_OFFSET_BY_AIRCRAFT[aircraft]
    best, best_err = "pilot", math.inf
    for seat, labels in seat_args.items():
        errs = []
        for record in session:
            for k, (label, out) in enumerate(zip(labels, _OUT_LABELS, strict=True)):
                arg_v, out_v = num(record, label), num(record, out)
                if arg_v is not None and out_v is not None:
                    errs.append(abs(scale[k] * arg_v + offset[k] - out_v))
        if errs and statistics.fmean(errs) < best_err:
            best, best_err = seat, statistics.fmean(errs)
    return best


def _law_rows(session: Sequence[Record], aircraft: str = "Mi-24P") -> list[str]:
    seat = _SEAT_ARGS_BY_AIRCRAFT[aircraft][_flown_seat(session, aircraft)]
    scale = _SEAT_SCALE_BY_AIRCRAFT[aircraft]
    offset = _SEAT_OFFSET_BY_AIRCRAFT[aircraft]
    out = []
    for record in session:
        values: list[str] = []
        for name in _LAW_FIELDS:
            if name.startswith("seat_"):
                k = ("seat_p", "seat_r", "seat_c", "seat_y").index(name)
                v = num(record, seat[k])
                v = None if v is None else scale[k] * v + offset[k]
            else:
                v = num(record, name)
            values.append("n" if v is None else repr(v))
        out.append(" ".join(values))
    return out


@dataclass(frozen=True)
class LawStep:
    t: float
    left: float | None
    pace: float | None
    limit: str
    handback: str | None
    cmd: tuple[float | None, ...]
    cockpit: tuple[float | None, ...]


def _opt(token: str) -> float | None:
    return None if token == "n" else float(token)


def _run_lua(driver: str, args: Sequence[str], rows: Sequence[str]) -> list[str]:
    """Runs `driver` with the Petrobrain directory and `args` as its arguments and `rows` on
    stdin; its output lines. Raises without a Lua interpreter or on a Lua error."""
    exe = _lua_executable()
    if exe is None:
        raise RuntimeError("no Lua interpreter on PATH (luajit, lua5.1 or lua)")
    # The driver runs from a temporary file so that its `io.lines()` reads the rows from stdin.
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".lua", delete=False, encoding="utf-8"
    ) as handle:
        handle.write(driver)
        script = handle.name
    try:
        proc = subprocess.run(
            [exe, script, _PETROBRAIN_DIR.as_posix(), *args],
            input="\n".join(rows) + "\n",
            capture_output=True,
            text=True,
            check=False,
        )
    finally:
        Path(script).unlink(missing_ok=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip())
    return proc.stdout.splitlines()


def run_law(session: Sequence[Record], aircraft: str = "Mi-24P") -> list[LawStep]:
    """Steps `flight_law_one.update` over one session in a Lua interpreter (see the module
    docstring); empty without one. `aircraft` keys `flight_profile.lua`'s `PROFILES`
    (BL-21 stage 2f, default "Mi-24P")."""
    out = _run_lua(
        _law_driver(aircraft), [",".join(_LAW_FIELDS)], _law_rows(session, aircraft)
    )
    steps = []
    for line in out:
        tok = line.split()
        steps.append(
            LawStep(
                t=float(tok[0]),
                left=_opt(tok[1]),
                pace=_opt(tok[2]),
                limit=tok[3],
                handback=None if tok[5] == "-" else tok[5],
                cmd=tuple(_opt(x) for x in tok[6:10]),
                cockpit=tuple(_opt(x) for x in tok[10:14]),
            )
        )
    return steps


def law_report(steps: Sequence[LawStep]) -> list[str]:
    """The one law's replay over one session, in a few lines."""
    if not steps:
        return ["one law: no step with a readable speed and the signals present"]
    lines = [f"one law, one step ahead: {len(steps)} steps"]
    lefts = [s.left for s in steps if s.left is not None]
    if lefts:
        lines.append(
            f"control left: min {min(lefts):.2f}; under 0.6 {_share(lefts, 0.6):.2f} %,"
            f" under 0.4 {_share(lefts, 0.4):.2f} %"
        )
    paces = [s.pace for s in steps if s.pace is not None]
    if paces:
        lines.append(
            f"pace: min {min(paces):.2f}; under 1 {_share(paces, 0.999):.2f} %"
        )
    limits = Counter(s.limit for s in steps)
    lines.append(
        "collective bounded by: "
        + ", ".join(
            f"{name} {100.0 * count / len(steps):.1f} %"
            for name, count in limits.most_common()
        )
    )
    for name, k in (("stick", 0), ("roll stick", 1), ("collective", 2), ("pedals", 3)):
        asked = [
            abs(c - u)
            for s in steps
            if (c := s.cmd[k]) is not None and (u := s.cockpit[k]) is not None
        ]
        flown = [
            abs(b - a)
            for prev, cur in itertools.pairwise(steps)
            if (a := prev.cockpit[k]) is not None and (b := cur.cockpit[k]) is not None
        ]
        if asked and flown:
            ask50, ask99 = _percentiles(asked, (0.5, 0.99))
            fl50, fl99 = _percentiles(flown, (0.5, 0.99))
            lines.append(
                f"{name}: asked beyond the cockpit median {ask50:.4f}, 99th {ask99:.4f};"
                f" flown per step median {fl50:.4f}, 99th {fl99:.4f}"
            )
    episodes: list[tuple[float, float, Counter[str]]] = []
    for s in steps:
        if s.handback is None:
            continue
        if episodes and s.t - episodes[-1][1] <= 1.0:
            first, _, reasons = episodes[-1]
            reasons[s.handback] += 1
            episodes[-1] = (first, s.t, reasons)
        else:
            episodes.append((s.t, s.t, Counter([s.handback])))
    for first, last, reasons in episodes:
        lines.append(
            f"hand-back from t {first:.2f} to {last:.2f} s: "
            + ", ".join(reason for reason, _ in reasons.most_common())
        )
    return lines


def _share(values: Sequence[float], below: float) -> float:
    return 100.0 * sum(1 for v in values if v < below) / len(values)


def reference_report(session: Sequence[Record]) -> list[str]:
    """The one law's references as its own trace carries them: how often each reference's
    clock was slowed, how far the steered heading stood off the nose, and the sideslip at rest.
    Empty for a trace without them."""
    rows = [r for r in session if num(r, "ol_wait") is not None]
    if not rows:
        return []
    lines = [f"references, from the law's own trace: {len(rows)} steps"]
    for label, name in (
        ("ol_wait", "heading"),
        ("ol_wait_spd", "speed"),
        ("ol_wait_h", "height"),
    ):
        waits = [w for r in rows if (w := num(r, label)) is not None]
        if waits:
            lines.append(
                f"{name} clock slowed {_share(waits, 0.999):.2f} % of steps,"
                f" stopped {_share(waits, 0.001):.2f} %"
            )
    offsets = [
        abs((s - p + 180.0) % 360.0 - 180.0)
        for r in rows
        if (s := num(r, "ol_psi_s")) is not None and (p := num(r, "psi")) is not None
    ]
    if offsets:
        off50, off99 = _percentiles(offsets, (0.5, 0.99))
        lines.append(
            f"steered heading off the nose: median {off50:.2f} deg,"
            f" 99th {off99:.2f} deg, largest {max(offsets):.2f} deg"
        )
    rests = [b for r in rows if (b := num(r, "ol_beta_rest")) is not None]
    if rests:
        lines.append(f"sideslip at rest: {min(rests):+.2f} to {max(rests):+.2f} deg")
    return lines


#: A goal change of at least this much starts a change (height m, speed m/s); a change is read
#: until the next one or for at most `_CHANGE_WINDOW_S`.
_HEIGHT_CHANGE_MIN_M = 1.0
_SPEED_CHANGE_MIN_MPS = 0.5 / 3.6
_CHANGE_WINDOW_S = 60.0
#: The achieved upward acceleration is the vertical speed's slope over this many rows each
#: side, and is searched up to `_DELIVERY_MAX_LAG` rows behind what was asked
#: (`bench/height_lag.py`, which read 0.74 and 0.23 s on card 1's 27 m climb).
_SLOPE_HALF_ROWS = 10
_DELIVERY_MAX_LAG = 40
#: A reversal of the nose counts when it comes back by more than this, deg (1.15 (6)).
_NOSE_REVERSAL_DEG = 2.0
#: The early nod of a speed change is read in the first `_NOD_WINDOW_S` after the goal changes,
#: once the nose has gone more than `_NOD_START_DEG` the change's way (`bench/speed_nod.lua`'s
#: 12 s and 0.5 deg); its first turning point is the first extreme it comes back from by more
#: than `_NOD_TURN_DEG` (the trace's own jitter; a smaller nod reads as none).
_NOD_WINDOW_S = 12.0
_NOD_START_DEG = 0.5
_NOD_TURN_DEG = 0.1
#: The lift fit's vertical speed slope is over this many rows each side and needs at least
#: `_LIFT_FIT_MIN_ROWS` rows (`bench/lift_per_vs_fit.py`), and ends `_LIFT_FIT_AFTER_S` after
#: the height is inside 2 m for good (card 2: 0.50 and 0.49 m/s^2 per m/s, the bench's 0.50 and
#: 0.50; read to the next goal, the descent gave 0.47); "inside the goal" is within `_INSIDE_M`;
#: the collective's movement is its change over at least `_RATE_SPAN_S`; a height clock under
#: `_CLOCK_SLOWED` has slowed.
_LIFT_FIT_HALF_ROWS = 8
_LIFT_FIT_MIN_ROWS = 100
_LIFT_FIT_AFTER_S = 10.0
_INSIDE_M = 2.0
_RATE_SPAN_S = 0.25
_CLOCK_SLOWED = 0.999
#: The nose is read against the heading reference while the reference is at rest (under the
#: settle rate, `turn_settle_deg_s` 0.3 deg/s) and the bank under `takeover_level_bank_deg`
#: (5 deg); off by more than `_NOSE_OFF_DEG` counts as off. A roll-out ends a stretch of the
#: reference moving that turned it by at least `_ROLL_OUT_MIN_DEG`. A hold: reference at rest,
#: bank under 5 deg, forward acceleration under 0.15 m/s^2 and vertical speed under 1 m/s for
#: `_HOLD_MIN_S` or more, its first `_HOLD_DROP_S` dropped.
_REF_AT_REST_DEG_S = 0.3
_LEVEL_BANK_DEG = 5.0
_NOSE_OFF_DEG = 1.0
_ROLL_OUT_MIN_DEG = 1.0
_HOLD_ACCEL_MPS2 = 0.15
_HOLD_VS_MPS = 1.0
_HOLD_MIN_S = 25.0
_HOLD_DROP_S = 10.0


def _wrap180(deg: float) -> float:
    return (deg + 180.0) % 360.0 - 180.0


def _settled(record: Record) -> tuple[float, float] | None:
    """(t, the nose less the heading reference, deg) for a row with the reference at rest and
    the bank level; None otherwise, or with a value missing."""
    t, psi, ref = num(record, "t"), num(record, "psi"), num(record, "ol_ref_hdg")
    ref_v, bank = num(record, "ol_ref_hdg_v"), num(record, "bank")
    if t is None or psi is None or ref is None or ref_v is None or bank is None:
        return None
    if abs(ref_v) >= _REF_AT_REST_DEG_S or abs(bank) >= _LEVEL_BANK_DEG:
        return None
    return t, _wrap180(psi - ref)


def nose_off_reference(rows: Sequence[Record]) -> tuple[float, float] | None:
    """The nose against the heading reference over `rows`: its largest distance (deg) while
    the reference is at rest and the bank level, and how long (s) it is off by more than
    `_NOSE_OFF_DEG` then, each row counted to the next. None when no row qualifies (no
    reference in the trace, or never at rest)."""
    worst: float | None = None
    off_s = 0.0
    for k, row in enumerate(rows):
        settled = _settled(row)
        if settled is None:
            continue
        t, e = settled
        worst = abs(e) if worst is None else max(worst, abs(e))
        t_next = num(rows[k + 1], "t") if k + 1 < len(rows) else None
        if abs(e) > _NOSE_OFF_DEG and t_next is not None and t_next > t:
            off_s += t_next - t
    return None if worst is None else (worst, off_s)


def _nose_text(rows: Sequence[Record]) -> str:
    nose = nose_off_reference(rows)
    if nose is None:
        return ""
    return (
        f"; nose off the heading reference at most {nose[0]:.2f} deg,"
        f" off by more than {_NOSE_OFF_DEG:.0f} deg for {nose[1]:.1f} s"
    )


def roll_outs(session: Sequence[Record]) -> list[tuple[int, int]]:
    """`(start, end)` for each roll-out: from the row where the heading reference comes to rest
    after turning by `_ROLL_OUT_MIN_DEG` or more, to the row where it moves again or
    `_CHANGE_WINDOW_S` later."""
    out: list[tuple[int, int]] = []
    moving_from: float | None = None
    i = 0
    while i < len(session):
        ref, ref_v = num(session[i], "ol_ref_hdg"), num(session[i], "ol_ref_hdg_v")
        if ref is None or ref_v is None:
            i += 1
            continue
        if abs(ref_v) >= _REF_AT_REST_DEG_S:
            if moving_from is None:
                moving_from = ref
            i += 1
            continue
        if (
            moving_from is not None
            and abs(_wrap180(ref - moving_from)) >= _ROLL_OUT_MIN_DEG
        ):
            t0 = num(session[i], "t")
            end = i + 1
            while end < len(session):
                t, v = num(session[end], "t"), num(session[end], "ol_ref_hdg_v")
                if v is not None and abs(v) >= _REF_AT_REST_DEG_S:
                    break
                if t is not None and t0 is not None and t - t0 > _CHANGE_WINDOW_S:
                    break
                end += 1
            out.append((i, end))
        moving_from = None
        i += 1
    return out


def holds(session: Sequence[Record]) -> list[tuple[int, int]]:
    """`(start, end)` of each hold (the `_HOLD_*` rule), the first `_HOLD_DROP_S` already
    dropped from `start`."""
    out: list[tuple[int, int]] = []

    def steady(record: Record) -> bool:
        a_f, v_u = num(record, "a_f"), num(record, "v_u")
        return (
            _settled(record) is not None
            and a_f is not None
            and abs(a_f) < _HOLD_ACCEL_MPS2
            and v_u is not None
            and abs(v_u) < _HOLD_VS_MPS
        )

    i = 0
    while i < len(session):
        if not steady(session[i]):
            i += 1
            continue
        j = i
        while j < len(session) and steady(session[j]):
            j += 1
        t0, t1 = num(session[i], "t"), num(session[j - 1], "t")
        if t0 is not None and t1 is not None and t1 - t0 >= _HOLD_MIN_S:
            k = i
            while (
                k < j
                and (tk := num(session[k], "t")) is not None
                and tk - t0 < _HOLD_DROP_S
            ):
                k += 1
            out.append((k, j))
        i = j
    return out


def rest_report(session: Sequence[Record]) -> list[str]:
    """Per roll-out, the nose against the heading reference (`nose_off_reference`); per hold,
    the sideslip at rest's trim `ol_beta_trim` (a trace without it gives no hold line)."""
    lines: list[str] = []
    for start, end in roll_outs(session):
        text = _nose_text(session[start:end])
        if text:
            lines.append(
                f"roll-out at t {_fmt(num(session[start], 't'), '.1f')} s{text}"
            )
    for start, end in holds(session):
        rows = session[start:end]
        trims = [b for r in rows if (b := num(r, "ol_beta_trim")) is not None]
        speeds = [v for r in rows if (v := _ias_kmh(r)) is not None]
        if not trims or not speeds:
            continue
        t0, t1 = num(rows[0], "t"), num(rows[-1], "t")
        span = t1 - t0 if t0 is not None and t1 is not None else 0.0
        lines.append(
            f"hold at t {_fmt(t0, '.1f')} s, {span:.0f} s at {statistics.fmean(speeds):.0f} km/h:"
            f" trim {statistics.fmean(trims):+.2f} deg ({min(trims):+.2f} to {max(trims):+.2f})"
        )
    return lines


def performance_report(session: Sequence[Record]) -> list[str]:
    """How far the ground took the two values toward their performance ends, read from the
    law's own trace. The climb: the seconds the height plan's climb bound (`ol_climb_top`) stood
    above the routine climb and its largest value, beside the largest climb the ground needed
    (`ol_perf_h`). The slowing: the seconds the speed plan's slowing bound (`ol_slow_pace`) stood
    above the routine pace, its largest value, and the largest speed flown above the speed goal
    flown (`ol_perf_v`). And the sideslip pedal's range (`ol_slip_p`). A trace without these
    fields gives no line."""
    lines: list[str] = []
    tops = [(num(r, "t"), num(r, "ol_climb_top"), num(r, "ol_perf_h")) for r in session]
    tops_seen = [(t, c, w) for t, c, w in tops if t is not None and c is not None]
    if tops_seen:
        routine = min(c for _, c, _ in tops_seen)
        above = _seconds_where(tops_seen, lambda c: c > routine + 1e-6)
        needs = [w for _, _, w in tops_seen if w is not None]
        lines.append(
            f"climb bound for ground: above the routine {routine:.1f} m/s for {above:.1f} s,"
            f" largest {max(c for _, c, _ in tops_seen):.1f} m/s;"
            f" the ground needed at most {_fmt(max(needs) if needs else None, '.1f')} m/s"
        )
    paces = [
        (num(r, "t"), num(r, "ol_slow_pace"), num(r, "ol_perf_v")) for r in session
    ]
    paces_seen = [(t, p, e) for t, p, e in paces if t is not None and p is not None]
    if paces_seen:
        routine = min(p for _, p, _ in paces_seen)
        above = _seconds_where(paces_seen, lambda p: p > routine + 1e-6)
        excess = [e for _, _, e in paces_seen if e is not None]
        lines.append(
            f"slowing for ground: above the routine {routine:.2f} m/s^2 for {above:.1f} s,"
            f" largest {max(p for _, p, _ in paces_seen):.2f} m/s^2;"
            f" speed flown at most {_fmt(max(excess) * 3.6 if excess else None, '.0f')} km/h"
            " over the speed goal flown"
        )
    slips = [s for r in session if (s := num(r, "ol_slip_p")) is not None]
    if slips:
        lines.append(
            f"sideslip pedal (D10-5): {min(slips):+.3f} to {max(slips):+.3f} of pedal"
        )
    return lines


#: A climb, for `best_climb_report`: the vertical speed over this, m/s (the user's climb-end
#: reading: "VSI <= +3 m/s"). The collective near its top: within this of +1 (up). The speed
#: under which that counts, km/h.
_CLIMB_VS_MPS = 3.0
_C_TOP_WITHIN = 0.05
_C_TOP_UNDER_KMH = 125.0
#: The collective's pace, /s (`one_law.c_pace`): the pedal line at it is not binding.
_FULL_PACE = 0.4


def best_climb_report(session: Sequence[Record]) -> list[str]:
    """How far the ground asked at the commanded speed (`ol_lift_w`), the lift toward the
    best-climb speed (`ol_lift`) and the climb's open end (`ol_open`); then, per climb (rows
    with the vertical speed over 3 m/s), the seconds with the collective (`ck_c`, up = -ck_c)
    within 0.05 of its top under 125 km/h and the pedal's largest deflection either way
    (`ck_y`). A trace without the `ol_*` fields gives only the climbs."""
    lines: list[str] = []
    lifts = [(num(r, "t"), num(r, "ol_lift"), num(r, "ol_lift_w")) for r in session]
    lifts_seen = [
        (t, lift, w) for t, lift, w in lifts if t is not None and lift is not None
    ]
    if lifts_seen:
        asks = [w for _, _, w in lifts_seen if w is not None]
        lines.append(
            f"speed lift (D12-10): lift above 0 for"
            f" {_seconds_where(lifts_seen, lambda v: v > 0.0):.1f} s, largest"
            f" {max(v for _, v, _ in lifts_seen):.2f}; the ground asked at most"
            f" {_fmt(max(asks) if asks else None, '.1f')} m/s at the commanded speed"
        )
    opens = [o for r in session if (o := num(r, "ol_open")) is not None]
    if opens:
        lines.append(f"climb open end (D12-11): {min(opens):.2f} to {max(opens):.2f}")
    climb: list[Record] = []
    for r in [*session, {}]:
        vs = num(r, "v_u")
        if vs is not None and vs > _CLIMB_VS_MPS:
            climb.append(r)
            continue
        if len(climb) >= 2:
            lines.append(_climb_line(climb))
        climb = []
    return lines


def speed_goal_report(session: Sequence[Record]) -> list[str]:
    """The speed goal flown (`ol_goal_spd`, m/s in the trace) as its range in km/h, and the
    highest speed flown beside it. A trace without the field gives no line."""
    goals = [g * 3.6 for r in session if (g := num(r, "ol_goal_spd")) is not None]
    if not goals:
        return []
    speeds = [v for r in session if (v := _ias_kmh(r)) is not None]
    return [
        (
            f"speed goal flown (D13-2): {min(goals):.1f} to {max(goals):.1f} km/h;"
            f" speed flown at most {_fmt(max(speeds) if speeds else None, '.1f')} km/h"
        )
    ]


def slow_flight_report(session: Sequence[Record]) -> list[str]:
    """What the slow-flight trace fields read over the session. A trace without `ol_lam`
    gives no line."""
    lams = [x for r in session if (x := num(r, "ol_lam")) is not None]
    if not lams:
        return []

    def values(key: str) -> list[float]:
        return [x for r in session if (x := num(r, key)) is not None]

    lefts, lines = values("ol_ped_left"), values("ol_line_ped")
    yaws, clocks, drifts = (
        values("ol_yaw_star"),
        values("ol_yaw_out"),
        values("ol_drift"),
    )
    shut_s = 0.0
    for a, b in itertools.pairwise(session):
        ta, tb, line = num(a, "t"), num(b, "t"), num(a, "ol_line_ped")
        if (
            ta is not None
            and tb is not None
            and line is not None
            and line < _FULL_PACE - 1e-9
        ):
            shut_s += tb - ta
    return [
        (
            f"slow flight (D14-12): lambda {min(lams):.2f} to {max(lams):.2f};"
            f" pedal left at least {_fmt(min(lefts) if lefts else None, '.3f')};"
            f" pedal line at least {_fmt(min(lines) if lines else None, '.3f')} /s,"
            f" under the full pace {shut_s:.1f} s;"
            f" wanted yaw rate at most {_fmt(max(map(abs, yaws)) if yaws else None, '.1f')} deg/s;"
            f" speed-up clock at most {_fmt(max(clocks) if clocks else None, '.2f')} s;"
            f" drift hold at most {_fmt(max(map(abs, drifts)) if drifts else None, '.2f')} m/s^2"
        )
    ]


def beta_use_report(session: Sequence[Record]) -> list[str]:
    """The sideslip at rest every reader holds (`ol_beta_use`, deg, lambda x the learnt one)
    beside the learnt one (`ol_beta_rest`), each as its range. A trace without the field gives
    no line."""
    uses = [x for r in session if (x := num(r, "ol_beta_use")) is not None]
    if not uses:
        return []
    rests = [x for r in session if (x := num(r, "ol_beta_rest")) is not None]
    rest = f"{min(rests):.1f} to {max(rests):.1f} deg" if rests else "-"
    return [
        (
            f"sideslip at rest in use (D15-6): {min(uses):.1f} to {max(uses):.1f} deg;"
            f" learnt {rest}"
        )
    ]


def _climb_line(climb: Sequence[Record]) -> str:
    """One climb of `best_climb_report`."""
    t0, t1 = num(climb[0], "t"), num(climb[-1], "t")
    top_s = 0.0
    for a, b in itertools.pairwise(climb):
        ta, tb, c, ias = num(a, "t"), num(b, "t"), num(a, "ck_c"), _ias_kmh(a)
        if (
            ta is not None
            and tb is not None
            and c is not None
            and ias is not None
            and -c >= 1.0 - _C_TOP_WITHIN
            and ias < _C_TOP_UNDER_KMH
        ):
            top_s += tb - ta
    pedals = [abs(p) for r in climb if (p := num(r, "ck_y")) is not None]
    speeds = [v for r in climb if (v := _ias_kmh(r)) is not None]
    return (
        f"climb t {_fmt(t0, '.1f')} to {_fmt(t1, '.1f')} s"
        f" ({_fmt(min(speeds) if speeds else None, '.0f')} to"
        f" {_fmt(max(speeds) if speeds else None, '.0f')} km/h):"
        f" collective within {_C_TOP_WITHIN} of its top under {_C_TOP_UNDER_KMH:.0f} km/h"
        f" for {top_s:.1f} s; pedal at most {_fmt(max(pedals) if pedals else None, '.2f')}"
    )


def _seconds_where(
    rows: Sequence[tuple[float | None, float | None, float | None]],
    test: Callable[[float], bool],
) -> float:
    """The time, s, over which the second value of consecutive rows passes `test`, each row
    counted until the next."""
    total = 0.0
    for (t0, v0, _), (t1, _, _) in itertools.pairwise(rows):
        if t0 is not None and t1 is not None and v0 is not None and test(v0):
            total += t1 - t0
    return total


def _goal_changes(
    session: Sequence[Record], label: str, least: float
) -> list[tuple[int, int, float, float]]:
    """`(start, end, old goal, new goal)` for each change of `label` by `least` or more; `end`
    is the next change or `_CHANGE_WINDOW_S` later, whichever is first."""
    marks: list[tuple[int, float, float]] = []
    last: float | None = None
    for i, record in enumerate(session):
        goal = num(record, label)
        if goal is None:
            continue
        if last is not None and abs(goal - last) >= least:
            marks.append((i, last, goal))
        last = goal
    out = []
    for k, (start, old, new) in enumerate(marks):
        t0 = num(session[start], "t")
        assert t0 is not None
        end = marks[k + 1][0] if k + 1 < len(marks) else len(session)
        while end > start + 1:
            t_end = num(session[end - 1], "t")
            assert t_end is not None
            if t_end - t0 <= _CHANGE_WINDOW_S:
                break
            end -= 1
        out.append((start, end, old, new))
    return out


def _past_and_back(errors: Sequence[float]) -> tuple[float, float]:
    """Furthest past the goal, and after first passing it, furthest back through it (the
    errors signed so that past the goal is positive)."""
    past, back, passed = -math.inf, 0.0, False
    for e in errors:
        past = max(past, e)
        passed = passed or e > 0.0
        if passed:
            back = max(back, -e)
    return past, back


def delivery(
    rows: Sequence[tuple[float, float, float]],
) -> tuple[float, float] | None:
    """The lift row's delivery: `rows` of (t, vertical speed, asked upward acceleration
    `ol_a_u`). The achieved upward acceleration is the vertical speed's slope; it is fitted as
    gain x what was asked some rows earlier, the lag with the smallest residual. Returns
    (gain, lag s), or None with too few rows or nothing asked."""
    n = len(rows)
    if n < 2 * _SLOPE_HALF_ROWS + _DELIVERY_MAX_LAG:
        return None
    acc = []
    for i in range(n):
        lo, hi = max(0, i - _SLOPE_HALF_ROWS), min(n - 1, i + _SLOPE_HALF_ROWS)
        span = rows[hi][0] - rows[lo][0]
        acc.append((rows[hi][1] - rows[lo][1]) / span if span > 0.0 else 0.0)
    best: tuple[float, int, float] | None = None
    for lag in range(_DELIVERY_MAX_LAG):
        xs = [rows[i - lag][2] for i in range(lag, n)]
        ys = acc[lag:]
        sxx = sum(x * x for x in xs)
        if sxx <= 0.0:
            return None
        gain = sum(x * y for x, y in zip(xs, ys, strict=True)) / sxx
        res = sum((y - gain * x) ** 2 for x, y in zip(xs, ys, strict=True))
        if best is None or res < best[0]:
            best = (res, lag, gain)
    assert best is not None
    dt = statistics.median(rows[i + 1][0] - rows[i][0] for i in range(n - 1))
    return best[2], best[1] * dt


def _nose_reversals(noses: Sequence[float]) -> int:
    """How many times the nose turns back by more than `_NOSE_REVERSAL_DEG` from its last
    extreme."""
    if not noses:
        return 0
    # Until the first move of more than the threshold there is no direction: the highest and
    # lowest so far are both candidates for the first extreme.
    high = low = noses[0]
    direction, count = 0, 0
    for nose in noses[1:]:
        if direction == 0:
            high, low = max(high, nose), min(low, nose)
            if nose < high - _NOSE_REVERSAL_DEG:
                direction, low = -1, nose
            elif nose > low + _NOSE_REVERSAL_DEG:
                direction, high = 1, nose
        elif direction > 0:
            if nose > high:
                high = nose
            elif nose < high - _NOSE_REVERSAL_DEG:
                direction, low, count = -1, nose, count + 1
        else:
            if nose < low:
                low = nose
            elif nose > low + _NOSE_REVERSAL_DEG:
                direction, high, count = 1, nose, count + 1
    return count


def early_nod(
    rows: Sequence[tuple[float, float]], speed_up: bool
) -> tuple[float, float] | None:
    """The early nod of a speed change: `rows` of (t, nose deg) from the goal's change, the
    nose going down for a speed-up and up for a slow-down. Returns (how far the nose comes back
    from its first turning point inside `_NOD_WINDOW_S`, the turning point's time after the
    first row), or None when it does not turn in that window."""
    if not rows:
        return None
    way = -1.0 if speed_up else 1.0
    t0, start = rows[0]
    extreme: tuple[float, float] | None = None
    turned = False
    nod = 0.0
    for t, nose in rows:
        if t - t0 > _NOD_WINDOW_S:
            break
        if extreme is None:
            if (nose - start) * way > _NOD_START_DEG:
                extreme = (t, nose)
            continue
        if not turned:
            if (nose - extreme[1]) * way > 0.0:
                extreme = (t, nose)
            elif (extreme[1] - nose) * way > _NOD_TURN_DEG:
                turned = True
        if turned:
            nod = max(nod, (extreme[1] - nose) * way)
    if not turned or extreme is None:
        return None
    return nod, extreme[0] - t0


def _solve3(m: list[list[float]], b: list[float]) -> list[float] | None:
    """Three unknowns by elimination with partial pivoting; None when singular."""
    a = [row[:] + [b[i]] for i, row in enumerate(m)]
    for i in range(3):
        p = max(range(i, 3), key=lambda k: abs(a[k][i]))
        if abs(a[p][i]) < 1e-12:
            return None
        a[i], a[p] = a[p], a[i]
        for k in range(i + 1, 3):
            f = a[k][i] / a[i][i]
            for j in range(i, 4):
                a[k][j] -= f * a[i][j]
    x = [0.0, 0.0, 0.0]
    for i in reversed(range(3)):
        x[i] = (a[i][3] - sum(a[i][j] * x[j] for j in range(i + 1, 3))) / a[i][i]
    return x


def lift_fit(rows: Sequence[tuple[float, float, float]]) -> tuple[float, float] | None:
    """The lift row's two cells as the aircraft gave them over a height change
    (`bench/lift_per_vs_fit.py`): `rows` of (t, vertical speed m/s, collective + up), and the
    upward acceleration (the vertical speed's slope) fitted as k0 + cell x (collective moved)
    - z_w x vertical speed. Returns (cell m/s^2 per 1.0, z_w m/s^2 per m/s), or None with too
    few rows or nothing moving."""
    n = len(rows)
    if n < _LIFT_FIT_MIN_ROWS:
        return None
    half = _LIFT_FIT_HALF_ROWS
    acc = []
    for i in range(n):
        lo, hi = max(0, i - half), min(n - 1, i + half)
        span = rows[hi][0] - rows[lo][0]
        if span <= 0.0:
            return None
        acc.append((rows[hi][1] - rows[lo][1]) / span)
    cols = [[1.0] * n, [r[2] - rows[0][2] for r in rows], [-r[1] for r in rows]]
    m = [
        [sum(x * y for x, y in zip(ci, cj, strict=True)) for cj in cols] for ci in cols
    ]
    b = [sum(x * y for x, y in zip(ci, acc, strict=True)) for ci in cols]
    x = _solve3(m, b)
    if x is None or not all(math.isfinite(v) for v in x):
        return None
    return x[1], x[2]


def _fastest(rows: Sequence[tuple[float, float]]) -> float | None:
    """The largest |change| / time of `rows` of (t, value), each change over the first row at
    least `_RATE_SPAN_S` later (a row-to-row difference reads the trace's own jitter)."""
    best: float | None = None
    j = 0
    for i in range(len(rows)):
        j = max(j, i + 1)
        while j < len(rows) and rows[j][0] - rows[i][0] < _RATE_SPAN_S:
            j += 1
        if j >= len(rows):
            break
        rate = abs(rows[j][1] - rows[i][1]) / (rows[j][0] - rows[i][0])
        best = rate if best is None else max(best, rate)
    return best


def _inside_for_good(rows: Sequence[tuple[float, float]], t0: float) -> float | None:
    """`rows` of (t, height error): the time after `t0` from which the error stays within
    `_INSIDE_M` to the end of the rows; None when it is outside at the end."""
    if not rows or abs(rows[-1][1]) > _INSIDE_M:
        return None
    last_out = t0
    for t, e in rows:
        if abs(e) > _INSIDE_M:
            last_out = t
    return last_out - t0


#: The plan's own generator from rest to a height change, its top rate set to a given rate
#: ("the plan drawn for the rate held"): one line in per change, `change m, rate m/s, IAS
#: km/h`; one line out, the time after which it stays within 2 m of the change.
def _plan_driver(aircraft: str) -> str:
    return (
        _lua_head(aircraft)
        + r"""
local dt, inside = 0.038, 2.0
for line in io.lines() do
    local change, rate, ias = line:match("(%S+) (%S+) (%S+)")
    change, rate, ias = tonumber(change), tonumber(rate), tonumber(ias)
    local row = L.height_plan_row(ias, LIMITS, P)
    if change > 0 then row.v_hi = math.min(row.v_hi, rate) else row.v_lo = math.max(row.v_lo, -rate) end
    local ref, t, t_out = { x = 0.0, v = 0.0, a = 0.0 }, 0.0, 0.0
    while t < 900.0 do
        ref = L.advance_reference(ref, change - ref.x, 0.0, row, dt, 1.0, P.one_law.gen_end_share)
        t = t + dt
        local e = math.abs(change - ref.x)
        if e > inside then
            t_out = t
        elseif e < 0.01 and math.abs(ref.v) < 0.01 then
            break
        end
    end
    print(string.format("%.3f", t_out))
end
"""
    )


def plan_times(
    changes: Sequence[tuple[float, float, float]], aircraft: str = "Mi-24P"
) -> list[float]:
    """For each (change m, rate held m/s, IAS km/h), the time the height plan's own generator
    takes to stay within 2 m of the change with its top rate set to the rate held. Needs a Lua
    interpreter. `aircraft` keys `flight_profile.lua`'s `PROFILES` (BL-21 stage 2f)."""
    if not changes:
        return []
    out = _run_lua(
        _plan_driver(aircraft), [], [f"{c!r} {r!r} {v!r}" for c, r, v in changes]
    )
    return [float(line) for line in out]


def _ias_kmh(record: Record) -> float | None:
    ias = num(record, "ias")
    if ias is not None:
        return ias
    m_ias = num(record, "m_ias")
    return None if m_ias is None else m_ias * 3.6


def change_report(session: Sequence[Record]) -> list[str]:
    """Each height and speed change the law was given: how far past the goal and back
    through it. A height change also gives the lift row's delivery, achieved over asked upward
    acceleration, the lift cell and the lift lost per m/s of vertical speed as the aircraft gave
    them, the lowest collective and its fastest movement, the largest vertical speed, when the
    height was inside 2 m for good, the lowest height clock and, where it slowed, the time the
    plan's own generator needs with its top rate set to the largest vertical speed held (at most
    3 s more). A speed change gives the lowest nose (not below -10 deg), the early nod (how far
    the nose comes back from its first turning point, and when), the nose's reversals by more
    than 2 deg and the nose against the heading reference."""
    lines: list[str] = []
    owed: list[tuple[int, float, float, float, float | None]] = []
    for start, end, old, new in _goal_changes(
        session, "alt_goal_m", _HEIGHT_CHANGE_MIN_M
    ):
        sign = 1.0 if new > old else -1.0
        window = session[start:end]
        errors = []
        timed = []
        for r in window:
            h = num(r, "m_alt") if r.get("alt_ref") == "baro" else num(r, "m_agl")
            t = num(r, "t")
            if h is not None:
                errors.append((h - new) * sign)
                if t is not None:
                    timed.append((t, h - new))
        if not errors:
            continue
        past, back = _past_and_back(errors)
        rows = [
            (t, w, a)
            for r in window
            if (t := num(r, "t")) is not None
            and (w := num(r, "v_u")) is not None
            and (a := num(r, "ol_a_u")) is not None
        ]
        fit = delivery(rows)
        ratio = (
            f"; achieved upward acceleration {fit[0]:.2f} x asked, {fit[1]:.2f} s later"
            if fit is not None
            else "; delivery: no law fields"
        )
        t0 = num(session[start], "t")
        extra = ""
        speeds = [w * sign for r in window if (w := num(r, "v_u")) is not None]
        held = max(speeds) if speeds else None
        if held is not None:
            extra += f"; largest vertical speed {held:.2f} m/s"
        inside = _inside_for_good(timed, t0) if t0 is not None else None
        extra += (
            f"; inside 2 m for good from {inside:.1f} s"
            if inside is not None
            else "; not inside 2 m for good"
        )
        collective = [
            (t, -c)
            for r in window
            if (t := num(r, "t")) is not None and (c := num(r, "ck_c")) is not None
        ]
        if collective:
            fastest = _fastest(collective)
            extra += f"; collective lowest {min(c for _, c in collective):+.2f}" + (
                f", fastest {fastest:.2f} /s" if fastest is not None else ""
            )
        # The fit stops `_LIFT_FIT_AFTER_S` after the height is inside 2 m for good: the
        # hold after it moves nothing and only adds the hold's noise.
        fit_end = (
            t0 + inside + _LIFT_FIT_AFTER_S
            if t0 is not None and inside is not None
            else math.inf
        )
        cells = lift_fit(
            [
                (t, w, -c)
                for r in window
                if (t := num(r, "t")) is not None
                and t <= fit_end
                and (w := num(r, "v_u")) is not None
                and (c := num(r, "ck_c")) is not None
            ]
        )
        if cells is not None:
            extra += (
                f"; lift cell {cells[0]:.2f} m/s^2 per 1.0,"
                f" lift lost {cells[1]:.2f} m/s^2 per m/s"
            )
        clocks = [w for r in window if (w := num(r, "ol_wait_h")) is not None]
        if clocks:
            extra += f"; height clock lowest {min(clocks):.2f}"
            ias = _ias_kmh(session[start])
            if (
                min(clocks) < _CLOCK_SLOWED
                and held is not None
                and held > 0.0
                and ias is not None
            ):
                owed.append((len(lines), new - old, held, ias, inside))
        lines.append(
            f"height change at t {_fmt(t0, '.1f')} s: {new - old:+.1f} m;"
            f" past {past:.2f} m, back through {back:.2f} m{ratio}{extra}"
        )
    if owed:
        try:
            times: list[float | None] = list(
                plan_times([(ch, rate, v) for _, ch, rate, v, _ in owed])
            )
        except RuntimeError:
            times = [None] * len(owed)
        for (k, _, rate, _, inside), drawn in zip(owed, times, strict=True):
            if drawn is None:
                lines[k] += "; the plan drawn for the rate held: no Lua interpreter"
                continue
            lines[k] += (
                f"; the plan drawn for {rate:.2f} m/s: inside 2 m from {drawn:.1f} s"
                + (f" ({inside - drawn:+.1f} s)" if inside is not None else "")
            )
    for start, end, old, new in _goal_changes(
        session, "speed_goal", _SPEED_CHANGE_MIN_MPS
    ):
        sign = 1.0 if new > old else -1.0
        window = session[start:end]
        errors = [
            (v - new * 3.6) * sign for r in window if (v := _ias_kmh(r)) is not None
        ]
        noses = [n for r in window if (n := num(r, "pitch")) is not None]
        if not errors or not noses:
            continue
        past, back = _past_and_back(errors)
        nod = early_nod(
            [
                (t, n)
                for r in window
                if (t := num(r, "t")) is not None and (n := num(r, "pitch")) is not None
            ],
            new > old,
        )
        nod_text = (
            f"; early nod {nod[0]:.2f} deg at {nod[1]:.1f} s"
            if nod is not None
            else "; early nod: none"
        )
        lines.append(
            f"speed change at t {_fmt(num(session[start], 't'), '.1f')} s:"
            f" {(new - old) * 3.6:+.0f} km/h; past {past:.2f} km/h, back through {back:.2f} km/h;"
            f" lowest nose {min(noses):+.1f} deg{nod_text};"
            f" nose reversals over {_NOSE_REVERSAL_DEG:.0f} deg: {_nose_reversals(noses)}"
            f"{_nose_text(window)}"
        )
    return lines


#: The recorded leg read ahead of each row for the ground replay: the relayed grid's own rows,
#: every 200 m to 1000 m (body-layer's `TERRAIN_STEP_M`, `TERRAIN_LOOKAHEAD_M`), on the track
#: only.
_GROUND_STEP_M = 200.0
_GROUND_ROWS = 5


def _ground_driver(aircraft: str) -> str:
    return (
        _lua_head(aircraft)
        + r"""
local CFG = P.one_law
local function finite(v) return type(v) == "number" and v == v and v ~= math.huge and v ~= -math.huge end
local function fmt(v) return finite(v) and string.format("%.5f", v) or "n" end
local v_rise = CFG.ground_rise_share * P.routine_climb_rate_mps
local mode, datum = "follow", nil
for line in io.lines() do
    -- An explicit index: a missing value ("n") is a hole, and `#` is not defined over one.
    local r, n = {}, 0
    for tok in string.gmatch(line, "%S+") do
        n = n + 1
        r[n] = (tok ~= "n") and tonumber(tok) or nil
    end
    local t, g0, asl, w, v, goal, eng = r[1], r[2], r[3], r[4], r[5], r[6], r[7]
    local pts = {}
    for k = 8, n - 1, 2 do
        if r[k] ~= nil and r[k + 1] ~= nil then pts[#pts + 1] = { r[k], r[k + 1] } end
    end
    local e0, e1, need, allowed = nil, nil, nil, nil
    if finite(g0) and finite(v) and v >= P.terrain_min_speed_mps then
        e0 = L.ground_line(pts, g0, v, 0.0, v_rise, P.terrain_lead_s)
        e1 = L.ground_line(pts, g0, v, CFG.ground_rate_ahead_s, v_rise, P.terrain_lead_s)
        local lag = CFG.ground_need_lag_s * (L.engine_factor(eng, CFG) or CFG.f_max)
        local f_eff = LIMITS.floor_agl_m
        if finite(goal) then f_eff = math.min(f_eff, goal) end
        local line_c = f_eff * (1.0 - P.floor_relief_deadband_frac)
        need = L.need_ahead(pts, asl, w, v, line_c, lag, P)
        allowed = L.speed_allowed(pts, asl, v, line_c, lag, P)
        if finite(goal) and finite(asl) then
            -- As the law: never more height over the ground ahead than he has (a goal is not ground).
            local set = L.speed_allowed(pts, asl, v,
                math.min(goal * (1.0 - P.terrain_follow_deadband_frac), asl - g0), lag, P)
            if type(set) == "number" and (type(allowed) ~= "number" or set < allowed) then allowed = set end
        end
    end
    -- The mode as the line alone gives it: the plan is taken as arrived and at rest.
    local band = finite(goal) and P.terrain_follow_deadband_frac * goal or nil
    mode, datum = L.ground_mode(mode, datum, e0, band, false)
    if mode == "follow" and e0 ~= nil and e1 ~= nil
        and L.ground_release(0.0, 0.0, (e1 - e0) / CFG.ground_rate_ahead_s, e1 - e0, band, P)
    then
        mode, datum = "hold", e0
    end
    print(string.format("%.3f %s %s %s %s", t, fmt(e0), mode, fmt(need),
        allowed == false and "none" or fmt(allowed)))
end
"""
    )


@dataclass(frozen=True)
class GroundStep:
    t: float
    line: float | None
    mode: str
    need: float | None
    #: m/s; None with no bound or missing
    allowed: float | None


def _ground_under(record: Record) -> float | None:
    """The ground's sea-level height under the aircraft: the law's own `ol_ground`, else the
    sea-level height less the radar height."""
    g = num(record, "ol_ground")
    if g is not None:
        return g
    asl, agl = num(record, "m_alt"), num(record, "m_agl")
    return None if asl is None or agl is None else asl - agl


def ground_rows(session: Sequence[Record], aircraft: str = "Mi-24P") -> list[str]:
    """One input line per row for `_ground_driver`: time, the ground under him, the sea-level
    height, the vertical speed, the ground speed, the AGL goal, the engine RPM, then the recorded
    ground on the track every 200 m to 1000 m ahead (the leg itself, where the aircraft later
    was: the distance flown is the ground speed integrated), `n` past the recording's end."""
    track: list[tuple[float, float]] = []
    s, last_t = 0.0, None
    dist: list[float | None] = []
    for record in session:
        t, v, g = num(record, "t"), num(record, "vg"), _ground_under(record)
        if t is not None and last_t is not None and v is not None:
            s += v * (t - last_t)
        last_t = t if t is not None else last_t
        dist.append(s)
        if g is not None:
            track.append((s, g))

    def ground_at(x: float) -> float | None:
        if not track or x > track[-1][0]:
            return None
        return _interp(track, x)

    out = []
    for record, here in zip(session, dist, strict=True):
        if aircraft in _OWN_GAUGES:
            eng = num(record, "eng")
        else:
            e40, e41 = num(record, "eng40"), num(record, "eng41")
            eng = None if e40 is None or e41 is None else min(e40, e41) * 110.0
        w = num(record, "vec_u")
        values: list[float | None] = [
            num(record, "t"),
            _ground_under(record),
            num(record, "m_alt"),
            w if w is not None else num(record, "v_u"),
            num(record, "vg"),
            num(record, "alt_goal_m") if record.get("alt_ref") != "baro" else None,
            eng,
        ]
        for k in range(1, _GROUND_ROWS + 1):
            d = k * _GROUND_STEP_M
            values += [d, None if here is None else ground_at(here + d)]
        out.append(" ".join("n" if v is None else repr(v) for v in values))
    return out


def run_ground(session: Sequence[Record], aircraft: str = "Mi-24P") -> list[GroundStep]:
    """The recorded leg through the one law's ground functions (`ground_line`, `need_ahead`,
    `speed_allowed`, `ground_mode`), row by row; raises without a Lua interpreter. `aircraft`
    keys `flight_profile.lua`'s `PROFILES` (BL-21 stage 2f, default "Mi-24P")."""
    rows = [r for r in session if num(r, "t") is not None]
    out = _run_lua(_ground_driver(aircraft), [], ground_rows(rows, aircraft))
    return [
        GroundStep(
            t=float(tok[0]),
            line=_opt(tok[1]),
            mode=tok[2],
            need=_opt(tok[3]),
            allowed=None if tok[4] in ("none", "n") else float(tok[4]),
        )
        for tok in (line.split() for line in out)
    ]


def ground_report(session: Sequence[Record], steps: Sequence[GroundStep]) -> list[str]:
    """The ground replay beside what was flown: the line, the mode, the floor's need ahead and
    the speed the ground allows, replayed and as the law's own trace carries them (`ol_gline`,
    `ol_tf`, `ol_need_ahead`, `ol_v_allow`), and the lowest height above ground flown."""
    if not steps:
        return ["ground replay: no rows"]
    by_t = {num(r, "t"): r for r in session}
    lines = [f"ground replay, the recorded leg read ahead: {len(steps)} rows"]
    gaps, switches, flown_switches = [], 0, 0
    prev_mode, prev_flown = None, None
    for step in steps:
        rec = by_t.get(step.t, {})
        flown = num(rec, "ol_gline")
        if step.line is not None and flown is not None:
            gaps.append(abs(step.line - flown))
        if prev_mode is not None and step.mode != prev_mode:
            switches += 1
        prev_mode = step.mode
        tf = rec.get("ol_tf")
        if isinstance(tf, str) and tf in ("hold", "follow"):
            if prev_flown is not None and tf != prev_flown:
                flown_switches += 1
            prev_flown = tf
    if gaps:
        lines.append(
            f"ground line against the flown one: largest {max(gaps):.2f} m,"
            f" median {statistics.median(gaps):.2f} m"
        )
    lines.append(f"hold-follow switches: replayed {switches}, flown {flown_switches}")
    needs = [s.need for s in steps if s.need is not None]
    flown_needs = [n for r in session if (n := num(r, "ol_need_ahead")) is not None]
    lines.append(
        f"floor's need ahead: replayed largest {_fmt(max(needs) if needs else None, '.2f')} m/s^2,"
        f" flown largest {_fmt(max(flown_needs) if flown_needs else None, '.2f')} m/s^2"
    )
    allowed = [s.allowed for s in steps if s.allowed is not None]
    flown_allowed = [a for r in session if (a := num(r, "ol_v_allow")) is not None]
    lines.append(
        "speed the ground allows: replayed slowest "
        f"{_fmt(min(allowed) * 3.6 if allowed else None, '.0f')} km/h,"
        f" flown slowest {_fmt(min(flown_allowed) * 3.6 if flown_allowed else None, '.0f')} km/h"
    )
    agls = [a for r in session if (a := num(r, "m_agl")) is not None]
    if agls:
        lines.append(f"lowest height above ground flown: {min(agls):.1f} m")
    return lines


def report(
    records: Sequence[Record],
    with_movements: bool,
    with_law: bool = False,
    with_ground: bool = False,
    aircraft: str = "Mi-24P",
) -> list[str]:
    lines = []
    for k, session in enumerate(sessions(records), start=1):
        t_first, t_last = num(session[0], "t"), num(session[-1], "t")
        lines.append(
            f"== session {k}: t {_fmt(t_first, '.1f')} to {_fmt(t_last, '.1f')} s"
        )
        if len(session) < 2:
            continue
        tm = timing(session)
        lines.append(
            f"estimator step {tm.step_dt_median_s * 1000:.1f} ms median, "
            f"{tm.step_dt_p95_s * 1000:.1f} ms 95th; "
            f"frame {_fmt(_ms(tm.frame_dt_median_s), '.1f')} ms median,"
            f" {_fmt(_ms(tm.frame_dt_p95_s), '.1f')} ms 95th; "
            f"frame rate {_fmt(tm.frame_rate_median_hz, '.0f')} Hz median"
        )
        events = step_events(session)
        if events:
            lines.append(
                "written step | t s | IAS km/h | load g | to cockpit s | to acceleration s"
                " | effect | matrix | ratio"
            )
        for event in events:
            res = measure_step(session, event)
            lines.append(
                f"{event.axis} {event.size:+.3f} | {event.t:.2f} | {_fmt(res.ias_kmh, '.0f')}"
                f" | {_fmt(res.load_g, '.2f')} | {_fmt(res.cockpit_delay_s, '.3f')}"
                f" | {_fmt(res.response_delay_s, '.3f')} | {_fmt(res.effect, '.1f')}"
                f" | {_fmt(res.cell, '.1f')} | {_fmt(res.ratio, '.2f')}"
            )
        lines.extend(reference_report(session))
        lines.extend(change_report(session))
        lines.extend(rest_report(session))
        lines.extend(performance_report(session))
        lines.extend(best_climb_report(session))
        lines.extend(speed_goal_report(session))
        lines.extend(slow_flight_report(session))
        lines.extend(beta_use_report(session))
        if with_movements:
            for label, name in (
                ("ck_p", "stick"),
                ("ck_r", "roll stick"),
                ("ck_y", "pedals"),
            ):
                moves = movements(session, label)
                lines.append(f"{name} ({label}): {len(moves)} movements")
                lines.extend(movement_table(moves))
        if with_law:
            steps = run_law(session, aircraft)
            lines.extend(law_report(steps))
            if with_movements:
                for k, name in ((0, "stick"), (1, "roll stick"), (3, "pedals")):
                    series: list[Record] = [{"t": s.t, "cmd": s.cmd[k]} for s in steps]
                    moves = movements(series, "cmd")
                    lines.append(f"one law's {name}: {len(moves)} movements")
                    lines.extend(movement_table(moves))
        if with_ground:
            lines.extend(ground_report(session, run_ground(session, aircraft)))
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("traces", nargs="+", type=Path)
    parser.add_argument(
        "--movements", action="store_true", help="movements by size, per control"
    )
    parser.add_argument(
        "--law",
        action="store_true",
        help="step the one law over the trace, one step ahead (needs luajit or lua)",
    )
    parser.add_argument(
        "--ground",
        action="store_true",
        help="replay the recorded leg through the one law's ground functions (needs luajit or lua)",
    )
    parser.add_argument(
        "--aircraft",
        choices=sorted(_SEAT_ARGS_BY_AIRCRAFT),
        default="Mi-24P",
        help="the flown aircraft, for the profile and seat args a trace is replayed against"
        ' (BL-21 stage 2f; default "Mi-24P")',
    )
    args = parser.parse_args(argv)
    for path in args.traces:
        with path.open(encoding="utf-8", errors="replace") as handle:
            records = parse_trace(handle)
        print(f"# {path} ({len(records)} trace lines)")
        for line in report(
            records, args.movements, args.law, args.ground, args.aircraft
        ):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
