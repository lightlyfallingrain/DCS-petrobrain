"""BL-B154 replay tool (`plans/flight-law-one-law/plan.md`, section 6, "For the build").

Petrobrain is a hobby add-on for the DCS World flight-simulation video game; the traces read here
are logs of the simulated Mi-24P that the player's AI copilot flies.

Reads one or more flight traces (`Logs\\aircraft_layer_flight_trace.log`, written while
`Scripts\\aircraft_layer_flight_debug.flag` is present) and reports, offline and read-only:

- **timing**: the estimator step, the DCS frame time and the frame rate (`fdt=`, `nfr=`), the
  Stage 0 card's "frame rate known";
- **written steps** (`sa=`/`sa_axis=`/`sa_off=`, the written-step aid): for each step, the delay
  from the written step to the cockpit (`ck_*`) and to the acceleration that follows (`qd`/`pd`/
  `rd`/`au_lift`), and the step's measured effect beside the effect matrix's cell at that speed
  and load -- the card's go criteria, "effect within 0.7 to 1.5 of the matrix" and "total delay
  under 0.2 s";
- **movements by size** (`--movements`): each control's movements in the run definition of the
  architect's `stickpace.py`, to read beside the pilot's table in plan section 1.12.

Stage 0 has no new law, so nothing here runs one: stepping `flight_law_one.update` over each
logged step, beside what was flown, is the tool's Stage 1 part.

Not part of the test suite's inputs: the logs are not in the repository. Standard library only,
like the rest of `aircraft-layer`.

    python tools/replay_one_law.py TRACE [TRACE ...] [--movements]
"""

from __future__ import annotations

import argparse
import itertools
import math
import re
import statistics
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

Record = dict[str, float | str | None]

_TOKEN = re.compile(r"(\S+?)=(\S*)")

#: Effect matrix, plan section 1.7 (amendment 1), per 1.0 of control. Duplicated here until
#: Stage 1 puts the law's own values in `flight_profile.lua`'s `one_law` block; this tool cannot
#: read Lua, so the two must be kept equal by hand then.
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
_LIFT = 5.5  # collective to lift, m/s^2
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


def parse_line(line: str) -> Record | None:
    """One trace line as `{label: value}`; numbers as floats, `nil` and non-finite as None."""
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


def matrix_cell(axis: str, ias_kmh: float, load_g: float | None) -> float | None:
    """The matrix's main cell for `axis` at this speed and load (plan 1.7, amendment 1); None for
    a cyclic cell without a load."""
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
        return _LIFT
    raise ValueError(f"unknown axis {axis!r}")


@dataclass(frozen=True)
class StepEvent:
    index: int
    t: float
    axis: str
    size: float


def step_events(records: Sequence[Record]) -> list[StepEvent]:
    """Each written step, at its first trace line with a step on."""
    events = []
    previous: tuple[object, object] = (None, None)
    for i, record in enumerate(records):
        axis, size = record.get("sa_axis"), num(record, "sa_off")
        current = (axis, size)
        stepping = isinstance(axis, str) and axis in _AXIS_FIELDS and size is not None
        if stepping and current != previous:
            t = num(record, "t")
            assert t is not None and isinstance(axis, str) and size is not None
            events.append(StepEvent(i, t, axis, size))
        previous = current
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
    cell = matrix_cell(event.axis, ias_kmh, load) if ias_kmh is not None else None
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


def report(records: Sequence[Record], with_movements: bool) -> list[str]:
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
        if with_movements:
            for label, name in (
                ("ck_p", "stick"),
                ("ck_r", "roll stick"),
                ("ck_y", "pedals"),
            ):
                moves = movements(session, label)
                lines.append(f"{name} ({label}): {len(moves)} movements")
                lines.extend(movement_table(moves))
    return lines


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("traces", nargs="+", type=Path)
    parser.add_argument(
        "--movements", action="store_true", help="movements by size, per control"
    )
    args = parser.parse_args(argv)
    for path in args.traces:
        with path.open(encoding="utf-8", errors="replace") as handle:
            records = parse_trace(handle)
        print(f"# {path} ({len(records)} trace lines)")
        for line in report(records, args.movements):
            print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
