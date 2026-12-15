"""BL-B154 plan amendment 6, bench only (DCS World video game add-on; sanity only).

How much upward acceleration the simulated Mi-24P loses per m/s of vertical
speed, read from a height change in a flight trace. Fits, over the rows of one
height change,

    a_u = k0 + cell * (c - c_start) - z_w * w

where a_u is the slope of the vertical speed (`v_u`, 8 rows each side), c the
collective in the cockpit (`ck_c`, sign turned so + is up), w the vertical
speed. `cell` is the lift cell (the law assumes 6.5 m/s^2 per 1.0) and `z_w`
the lift the vertical speed takes, m/s^2 per m/s. The toy plant had no such
term before amendment 6; with it at 0.5 /s the toy repeats card 2's height
changes (plan 1.16 (2)).

    python3 lift_per_vs_fit.py <trace.jsonl> t0 t1 [t0 t1 ...]

Only rows after the last time reset are read. Standard library only.

Card 2 (2026-12-05): 394 430 -> cell 6.03, z_w 0.50; 467 505 -> 6.84, 0.50.
Card 1, second mission: 29 75 -> 5.30, 0.54.
"""

import json
import math
import sys


def load(path: str) -> list[dict[str, object]]:
    rows: list[dict[str, object]] = []
    for line in open(path):
        try:
            r = json.loads(line)
        except ValueError:
            continue
        if rows and r["t"] < rows[-1]["t"] - 1.0:  # type: ignore[operator]
            rows = []
        rows.append(r)
    return rows


def solve3(m: list[list[float]], b: list[float]) -> list[float]:
    """Gaussian elimination with partial pivoting, 3 unknowns."""
    a = [row[:] + [b[i]] for i, row in enumerate(m)]
    n = 3
    for i in range(n):
        p = max(range(i, n), key=lambda k: abs(a[k][i]))
        a[i], a[p] = a[p], a[i]
        for k in range(i + 1, n):
            f = a[k][i] / a[i][i]
            for j in range(i, n + 1):
                a[k][j] -= f * a[i][j]
    x = [0.0] * n
    for i in reversed(range(n)):
        x[i] = (a[i][n] - sum(a[i][j] * x[j] for j in range(i + 1, n))) / a[i][i]
    return x


def fit(rows: list[dict[str, object]], t0: float, t1: float) -> None:
    seg = [r for r in rows if t0 <= r["t"] <= t1  # type: ignore[operator]
           and all(isinstance(r.get(k), (int, float)) and math.isfinite(r[k])  # type: ignore[arg-type]
                   for k in ("v_u", "ck_c"))]
    if len(seg) < 100:
        print(f"t {t0:.0f} to {t1:.0f} s: too few rows ({len(seg)})")
        return
    t = [float(r["t"]) for r in seg]  # type: ignore[arg-type]
    w = [float(r["v_u"]) for r in seg]  # type: ignore[arg-type]
    c = [-float(r["ck_c"]) for r in seg]  # type: ignore[arg-type]
    n, half = len(seg), 8
    acc = [(w[min(n - 1, i + half)] - w[max(0, i - half)])
           / (t[min(n - 1, i + half)] - t[max(0, i - half)]) for i in range(n)]
    cols = [[1.0] * n, [ci - c[0] for ci in c], [-wi for wi in w]]
    m = [[sum(x * y for x, y in zip(cols[i], cols[j])) for j in range(3)] for i in range(3)]
    b = [sum(x * y for x, y in zip(cols[i], acc)) for i in range(3)]
    k0, cell, z_w = solve3(m, b)
    rms = math.sqrt(sum((k0 + cell * cols[1][i] + z_w * cols[2][i] - acc[i]) ** 2 for i in range(n)) / n)
    print(f"t {t0:.0f} to {t1:.0f} s: rows {n}; lift cell {cell:.2f} m/s^2 per 1.0; "
          f"lift lost to the vertical speed {z_w:.2f} m/s^2 per m/s; "
          f"collective per m/s {z_w / cell:.3f}; rms {rms:.3f} m/s^2")


def main() -> None:
    rows = load(sys.argv[1])
    spans = [float(x) for x in sys.argv[2:]]
    for i in range(0, len(spans) - 1, 2):
        fit(rows, spans[i], spans[i + 1])


if __name__ == "__main__":
    main()
