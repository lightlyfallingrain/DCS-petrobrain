"""BL-B154 plan amendment 5, bench only (DCS World video game add-on; sanity only).

The height change of card 1 (2026-12-05, 473 m to 500 m at 200 km/h): why the
aircraft went 1.9 m past a height plan that itself ended 0.3 m past.

Step 1, from the trace alone: how much of the upward acceleration the law asked
for (`ol_a_u`) arrived (the slope of the vertical speed), and how late.

Step 2, a replay on the plan the law flew (`ol_ref_h`, `ol_ref_h_v`; a_ref is
its rate's slope):

    asked = a_ref + k_w * (v_ref - w) + k_h * (x_ref - h)
    a    -> share * asked, through a lag ; w' = a ; h' = w

with the share and the lag of step 1, and then with the whole of what is asked
arriving. It says what the shortfall costs. It does not say where the shortfall
comes from: a plant with a climb-rate loss and a slow collective loop was tried
here and did not fit (height rms 0.75 m against 0.20 m for the two numbers).

    python3 height_lag.py <trace.jsonl> [t0 t1]

Only rows after the last time reset are read (card 1's file holds two missions).
"""

import json
import math
import sys

K_W, K_H = 0.3, 0.05  # k_vs_error, k_alt_error (flight_profile.lua, existing)
DT = 0.038  # law step, s (measured, plan 1.13)

Row = tuple[float, float, float, float, float, float]


def load(path: str, t0: float, t1: float) -> list[Row]:
    rows: list[dict[str, object]] = []
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if rows and r["t"] < rows[-1]["t"] - 1.0:  # type: ignore[operator]
            rows = []
        rows.append(r)
    out: list[Row] = []
    for r in rows:
        vals = [r.get(k) for k in ("t", "ol_ref_h", "ol_ref_h_v", "m_agl", "v_u", "ol_a_u")]
        if all(isinstance(v, (int, float)) and math.isfinite(v) for v in vals) and t0 <= vals[0] <= t1:  # type: ignore[operator]
            out.append(tuple(float(v) for v in vals))  # type: ignore[arg-type]
    return out


def delivered(seg: list[Row]) -> tuple[float, float, float]:
    """Achieved upward acceleration (slope of the vertical speed) against the asked one."""
    n, half = len(seg), 10
    acc = [(seg[min(n - 1, i + half)][4] - seg[max(0, i - half)][4])
           / (seg[min(n - 1, i + half)][0] - seg[max(0, i - half)][0]) for i in range(n)]
    best = (1e9, 0, 0.0)
    for lag in range(0, 40, 2):
        xs = [seg[i - lag][5] for i in range(lag, n)]
        ys = acc[lag:]
        gain = sum(x * y for x, y in zip(xs, ys)) / sum(x * x for x in xs)
        res = math.sqrt(sum((y - gain * x) ** 2 for x, y in zip(xs, ys)) / len(xs))
        if res < best[0]:
            best = (res, lag, gain)
    return best[2], best[1] * DT, best[0]


def fly(seg: list[Row], share: float, lag: float) -> tuple[float, float]:
    """Returns (largest height past the plan's end, rms against the aircraft)."""
    t, _, _, h, w, _ = seg[0]
    a = 0.0
    goal = seg[-1][1]
    past, err2 = -1e9, 0.0
    for i in range(1, len(seg)):
        t1, x_ref, v_ref, h_meas, _, _ = seg[i]
        dt = t1 - t
        t = t1
        j0, j1 = max(0, i - 8), min(len(seg) - 1, i + 8)
        a_ref = (seg[j1][2] - seg[j0][2]) / (seg[j1][0] - seg[j0][0])
        asked = a_ref + K_W * (v_ref - w) + K_H * (x_ref - h)
        a += (share * asked - a) * min(1.0, dt / max(lag, DT))
        w += a * dt
        h += w * dt
        past = max(past, h - goal)
        err2 += (h - h_meas) ** 2
    return past, math.sqrt(err2 / (len(seg) - 1))


def main() -> None:
    path = sys.argv[1]
    t0, t1 = (float(sys.argv[2]), float(sys.argv[3])) if len(sys.argv) > 3 else (29.0, 75.0)
    seg = load(path, t0, t1)
    goal = seg[-1][1]
    print(f"rows {len(seg)}, plan {seg[0][1]:.1f} m -> {goal:.1f} m; the aircraft peaked "
          f"{max(s[3] for s in seg) - goal:+.2f} m, the plan {max(s[1] for s in seg) - goal:+.2f} m")
    gain, lag, res = delivered(seg)
    print(f"trace: achieved upward acceleration = {gain:.2f} x asked, {lag:.2f} s later (rms {res:.3f} m/s^2)")
    for share in (gain, 0.85, 1.0):
        past, rms = fly(seg, share, lag)
        print(f"replay, {share:.2f} of the asked acceleration arriving {lag:.2f} s late: "
              f"peak {past:+.2f} m past, height rms against the aircraft {rms:.2f} m")


if __name__ == "__main__":
    main()
