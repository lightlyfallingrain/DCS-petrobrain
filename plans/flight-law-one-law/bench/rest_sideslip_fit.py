"""BL-B154 plan amendment 8 (DCS World video game add-on; analysis only, no law code).

The sideslip the simulated Mi-24P rests at, against indicated airspeed, from the recorder traces of cards 2 to 6,
and what the rule of 1.18 would have held on those flights.

    python3 rest_sideslip_fit.py <trace.jsonl> [<trace.jsonl> ...]

Each trace is cut at its last time reset. Three parts:

1. Holds: rows the law flew with the gate of D5-3 open (ball within 0.01 of its centre 0.03, nose under 0.3 deg/s,
   heading plan under 0.3 deg/s, bank under 5 deg), forward acceleration under 0.15 m/s^2 and vertical speed under
   1 m/s, in stretches of 25 s or more, the first 10 s dropped. One mean per hold.
2. Fit: sideslip = a / V^n + b for n = 1, 2, 3, 4 and a straight line, least squares over the mean of each speed
   flown (so that the many holds at 200 km/h do not outweigh the rest), with each hold's residual.
3. Replay, open loop: with the steered heading on its reference, the nose is off the goal by the sideslip at rest
   the law holds less the sideslip the aircraft has. The sideslip is the aircraft's (the pedals hold the ball), so
   the flown sideslip, gate signals and speed give what a rule would have held, step for step. Printed: seconds
   with that difference over 1, 2 and 4 deg while level with the heading plan at rest, as flown and under the rule
   (function plus a trim learnt through the same gate; the take as flown, so the takes do not move).
"""

import json
import math
import statistics as st
import sys

A, B, V_LO, V_HI, TAU_S = 256000.0, -4.3, 150.0, 320.0, 5.0
KEYS = ("t", "mode", "ias", "aoss", "ball", "psidot", "bank", "ol_ref_hdg_v", "a_f", "v_u", "ol_beta_rest", "ol_ref_spd")


def fn(v_kmh):
    v = min(max(v_kmh, V_LO), V_HI)
    return A / (v * v) + B


def load(path):
    rows, last = [], -1.0
    with open(path) as f:
        for line in f:
            try:
                d = json.loads(line)
            except ValueError:
                continue
            t = d.get("t")
            if t is None:
                continue
            if t < last - 1.0:
                rows = []
            last = t
            rows.append(tuple(d.get(k) for k in KEYS))
    return rows


def gate(r):
    _, mode, ias, beta, ball, psidot, bank, ref_v = r[:8]
    if mode != "active" or None in (ias, beta, ball, psidot, bank, ref_v):
        return False
    return abs(ball - 0.03) < 0.01 and abs(psidot) < 0.3 and abs(bank) < 5.0 and abs(ref_v) < 0.3


def holds(rows):
    out, cur = [], []
    for r in rows:
        steady = gate(r) and r[8] is not None and r[9] is not None and abs(r[8]) < 0.15 and abs(r[9]) < 1.0
        if steady and (not cur or r[0] - cur[-1][0] <= 5.0):
            cur.append(r)
            continue
        if cur and cur[-1][0] - cur[0][0] >= 25.0:
            body = [x for x in cur if x[0] > cur[0][0] + 10.0]
            out.append((st.mean(x[2] for x in body), st.mean(x[3] for x in body)))
        cur = [r] if steady else []
    return out


def fit(points, basis):
    n = len(points)
    g = [basis(v) for v, _ in points]
    mg, mb = sum(g) / n, sum(b for _, b in points) / n
    a = sum((x - mg) * (b - mb) for x, (_, b) in zip(g, points)) / sum((x - mg) ** 2 for x in g)
    return a, mb - a * mg


def replay(rows):
    """Seconds over 1 / 2 / 4 deg and the worst, as flown and under the rule; rows 40 s after each take only."""
    trim, prev_t, t0 = None, None, None
    flown, rule = [], []
    for r in rows:
        t, mode, ias, beta, _, _, bank, ref_v = r[:8]
        if mode != "active" or ias is None or beta is None:
            trim, prev_t = None, None
            continue
        beta = max(-20.0, min(20.0, beta))
        if trim is None:
            trim, t0 = beta - fn(ias), t
        dt = t - prev_t if prev_t is not None else 0.038
        prev_t = t
        if gate(r):
            trim += (beta - fn(ias) - trim) * min(1.0, dt / TAU_S)
        if t - t0 >= 40.0 and bank is not None and ref_v is not None and abs(bank) < 5.0 and abs(ref_v) < 0.3:
            if r[10] is not None:
                flown.append((abs(r[10] - beta), dt))
            rule.append((abs(fn(ias) + trim - beta), dt))

    def line(e):
        return tuple(sum(dt for v, dt in e if v > lim) for lim in (1.0, 2.0, 4.0)) + (max(v for v, _ in e),)

    return line(flown), line(rule)


def main(paths):
    all_holds = []
    for path in paths:
        rows = load(path)
        h = holds(rows)
        all_holds += h
        flown, rule = replay(rows)
        print("%s\n   %d holds; over 1 / 2 / 4 deg: as flown %.0f / %.0f / %.0f s (worst %.1f deg); the rule %.0f / %.0f / %.0f s (worst %.1f deg)"
              % ((path, len(h)) + flown + rule))
    groups = {}
    for v, b in all_holds:
        groups.setdefault(int(round(v / 10.0)) * 10, []).append((v, b))
    means = [(st.mean(v for v, _ in g), st.mean(b for _, b in g)) for g in groups.values()]
    print("speeds flown, mean of the holds:", sorted((round(v, 1), round(b, 2), len(groups[int(round(v / 10.0)) * 10])) for v, b in means))
    forms = [("a/V + b", lambda v: 1.0 / v), ("a/V^2 + b", lambda v: v ** -2.0), ("a/V^3 + b", lambda v: v ** -3.0),
             ("a/V^4 + b", lambda v: v ** -4.0), ("a*V + b", lambda v: v)]
    for name, basis in forms:
        a, b = fit(means, basis)
        res = [bb - (a * basis(v) + b) for v, bb in all_holds]
        print("%-10s a %.5g b %.3f | per hold: rms %.2f, largest %.2f deg | at 120 km/h %.1f, at 280 km/h %.1f deg"
              % (name, a, b, math.sqrt(sum(x * x for x in res) / len(res)), max(abs(x) for x in res),
                 a * basis(120.0) + b, a * basis(280.0) + b))
    res = [b - fn(v) for v, b in all_holds]
    print("in force: %.0f / V^2 %+.1f | per hold: rms %.2f, largest %.2f deg"
          % (A, B, math.sqrt(sum(x * x for x in res) / len(res)), max(abs(x) for x in res)))
    for k in sorted(groups):
        rr = [b - fn(v) for v, b in groups[k]]
        print("   %d km/h: %d holds, measured less the function %+.2f (%+.2f to %+.2f) deg" % (k, len(rr), st.mean(rr), min(rr), max(rr)))


if __name__ == "__main__":
    main(sys.argv[1:])
