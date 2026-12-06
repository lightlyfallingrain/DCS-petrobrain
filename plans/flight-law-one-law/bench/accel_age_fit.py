"""BL-B154 plan amendment 7, bench only (DCS World video game add-on).

How old is the forward acceleration the law reads, against the nose angle it
adds the wanted change to? Over the first seconds of a speed change the speed
has hardly moved, so the forward acceleration is a straight line in the nose
angle: a_f(t) = c0 + c1 * pitch(t - age). The age with the smallest residual
is printed, with c1 (which should be near -g per radian, -0.171 m/s^2 per deg)
and what the nose's wanted value was carried past by (nose rate x age).

    python3 accel_age_fit.py <trace.jsonl> <t_start> [<t_start> ...]
"""

import json
import sys


def rows(path: str, t0: float, t1: float) -> list[tuple[float, float, float, float]]:
    out = []
    with open(path) as fh:
        for line in fh:
            d = json.loads(line)
            t = d.get("t")
            if t is None or t < t0 - 2.0 or t > t1:
                continue
            if d.get("a_f") is None or d.get("pitch") is None:
                continue
            out.append((t, d["a_f"], d["pitch"], d.get("thetadot") or 0.0))
    return out


def pitch_at(rs: list[tuple[float, float, float, float]], t: float) -> float:
    lo, hi = 0, len(rs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if rs[mid][0] <= t:
            lo = mid
        else:
            hi = mid
    a, b = rs[lo], rs[hi]
    if b[0] == a[0]:
        return a[2]
    return a[2] + (b[2] - a[2]) * (t - a[0]) / (b[0] - a[0])


def fit(rs: list[tuple[float, float, float, float]], t0: float, t1: float) -> None:
    best = (float("inf"), 0.0, 0.0, 0.0)
    for k in range(0, 81):
        age = k * 0.01
        xs, ys = [], []
        for t, a_f, _, _ in rs:
            if t0 <= t <= t1:
                xs.append(pitch_at(rs, t - age))
                ys.append(a_f)
        n = len(xs)
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        sxy = sum((x - mx) * (y - my) for x, y in zip(xs, ys))
        c1 = sxy / sxx
        c0 = my - c1 * mx
        res = (sum((y - c0 - c1 * x) ** 2 for x, y in zip(xs, ys)) / n) ** 0.5
        if res < best[0]:
            best = (res, age, c1, c0)
    q = max(abs(r[3]) for r in rs if t0 <= r[0] <= t1)
    print(
        f"t {t0:.0f} to {t1:.0f} s: age {best[1]:.2f} s, {best[2]:.3f} m/s^2 per deg, "
        f"rms {best[0]:.3f} m/s^2; fastest nose {q:.1f} deg/s, so carried {q * best[1]:.2f} deg past"
    )


if __name__ == "__main__":
    for arg in sys.argv[2:]:
        start = float(arg)
        fit(rows(sys.argv[1], start, start + 7.0), start, start + 7.0)
