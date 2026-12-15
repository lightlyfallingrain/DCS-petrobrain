"""Open-loop replay of 10a's target over the flown traces.

target trim = sideslip - (ball - centre) / g(V) - fn(V), on rows inside the gate (one law flying, nose rate
under 0.3 deg/s, bank under 5 deg, vertical speed under 1 m/s, collective within 0.01 of 2 s earlier, ball live).
"""
import pickle

import numpy as np

P = "rows.pkl"  # from trim_replay_rows.py, in the current directory
rows = pickle.load(open(P, "rb"))
a = np.array([r[2:10] for r in rows], float)
law = np.array([r[11] == "one" for r in rows])
card = np.array([r[0] for r in rows])
ias, aoss, ball, psidot, bank, vu, ckc, dc = a.T
gate = law & (np.abs(psidot) < 0.3) & (np.abs(bank) < 5) & (np.abs(vu) < 1.0) & (dc < 0.02) & (np.abs(aoss) < 20)


def fn(v):
    v = np.clip(v, 150, 320)
    return 256000.0 / v**2 - 4.3


def g_k(v, k=5.8e-7):
    v = np.clip(v, 150, 320)
    return k * v**2


def g_ab(v):
    v = np.clip(v, 150, 320)
    return 7.7e-7 * v**2 - 0.0091


print("gate rows", int(gate.sum()), "of", len(a))
print("band      card   n    as-built target (beta-fn): med  | 10a kV^2: med p10 p90 | 10a aV^2+b: med p10 p90 | ball off: med, p90|.|")
for lo, hi in [(140, 160), (190, 210), (240, 260)]:
    for cd in sorted(set(card)) + ["all"]:
        m = gate & (ias >= lo) & (ias < hi)
        if cd != "all":
            m &= card == cd
        if m.sum() < 800:
            continue
        e = ball[m] - 0.03
        t0 = aoss[m] - fn(ias[m])
        t1 = aoss[m] - e / g_k(ias[m]) - fn(ias[m])
        t2 = aoss[m] - e / g_ab(ias[m]) - fn(ias[m])
        q = lambda x: tuple(np.percentile(x, [50, 10, 90]).round(2))
        print(lo, hi, cd[5:] if cd != "all" else "all", int(m.sum()), "| %.2f |" % np.median(t0), q(t1), "|", q(t2), "| %.4f %.4f" % (np.median(e), np.percentile(np.abs(e), 90)))
