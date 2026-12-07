"""Ball per degree of sideslip by speed, from changes over a short window.

Changes (value now less value W s earlier) remove the slowly moving centre
(the collective's share, the trim), which is what biases a level regression
while the ball loop is closed. Regress d(ball) on d(sideslip), d(collective),
d(pedals).
"""
import glob
import os
import json
import sys

import numpy as np

R = os.environ.get("ACCEPTANCE_DIR", "docs/acceptance") + "/"  # the flight logs live in the repo root only
W = float(sys.argv[1]) if len(sys.argv) > 1 else 1.5
BK = float(sys.argv[2]) if len(sys.argv) > 2 else 8.0
files = sorted(glob.glob(R + "logs-2026-12-0[567]/b154-card*/**/trace*.jsonl", recursive=True))
D = []
for f in files:
    card = [p for p in f.split("/") if p.startswith("b154-card")][0]
    keys = ("t", "m_ias", "aoss", "ball", "psidot", "bank", "ck_c", "ck_y", "a_r", "v_u")
    L = []
    prev = None
    same = 0
    for line in open(f):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("law") != "one":
            continue
        if any(d.get(k) is None for k in keys):
            continue
        key = (d["ball"], d.get("a1100"), d.get("a1101"), d.get("a1102"), d.get("a1103"))
        same = same + 1 if key == prev else 0
        prev = key
        L.append([d[k] for k in keys] + [same])
    if len(L) < 1000:
        continue
    a = np.array(L, float)
    t = a[:, 0]
    j = np.searchsorted(t, t - W)
    ok = (t - t[j] > 0.8 * W) & (t - t[j] < 1.2 * W) & (a[:, 10] < 5) & (a[j, 10] < 5)
    # no frozen run inside the window: count of 'same' resets; approximate by both ends live
    d = a - a[j]
    for i in np.nonzero(ok)[0]:
        D.append((card, a[i, 1] * 3.6, d[i, 2], d[i, 3], d[i, 6] / 2, d[i, 7], abs(a[i, 5]), abs(a[j[i], 5]), d[i, 8], a[i, 2]))
card = np.array([x[0] for x in D])
A = np.array([x[1:] for x in D], float)
ias, db, dball, dc, dy, bk, bk0, dar, aoss = A.T
print("files", len(files), "rows", len(A), "window", W, "bank<", BK)
print("bin        n      g       k_c      k_y     r2    sd(dbeta)  | per card g")
pts = []
for lo, hi in [(140, 160), (160, 180), (180, 195), (195, 205), (205, 225), (225, 245), (245, 260)]:
    m = (ias >= lo) & (ias < hi) & (bk < BK) & (bk0 < BK) & (np.abs(db) > 0.3)
    n = int(m.sum())
    if n < 500:
        print(lo, hi, n, "few")
        continue
    X = np.column_stack([db[m], dc[m], dy[m]])
    b, *_ = np.linalg.lstsq(X, dball[m], rcond=None)
    r = dball[m] - X @ b
    r2 = 1 - (r**2).sum() / (dball[m] ** 2).sum()
    per = []
    for cd in sorted(set(card[m])):
        mm = m & (card == cd)
        if mm.sum() < 400:
            continue
        X2 = np.column_stack([db[mm], dc[mm], dy[mm]])
        b2, *_ = np.linalg.lstsq(X2, dball[mm], rcond=None)
        per.append("%s %.4f(%d)" % (cd[9:], b2[0], mm.sum()))
    print(lo, hi, n, round(b[0], 4), round(b[1], 4), round(b[2], 4), round(r2, 2), round(float(db[m].std()), 2), "|", " ".join(per))
    pts.append((float(ias[m].mean()), float(b[0]), n))
v = np.array([p[0] for p in pts])
g = np.array([p[1] for p in pts])
print("v", v.round(1))
print("g", g.round(4))
k = float((g * v**2).sum() / (v**4).sum())
print("g = k V^2  k=%.3e" % k, "fit", (k * v**2).round(4), "resid", (g - k * v**2).round(4))
Aa = np.column_stack([v**2, np.ones(len(v))])
ab, *_ = np.linalg.lstsq(Aa, g, rcond=None)
print("g = a V^2 + b  a=%.3e b=%.4f" % tuple(ab), "fit", (Aa @ ab).round(4), "resid", (g - Aa @ ab).round(4))
lp = np.polyfit(np.log(v), np.log(g), 1)
print("power: exponent %.2f" % lp[0], "fit", np.exp(np.polyval(lp, np.log(v))).round(4))
