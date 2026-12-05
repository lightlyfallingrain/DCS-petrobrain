"""BL-B154 plan amendment 5, bench only (DCS World video game add-on; sanity only).

A nose-yaw model fitted to card 1's flight of 2026-12-05 by open-loop replay:
the measured ground track (calm air), pedals and collective go in, the nose's
heading comes out and is compared with the aircraft's.

    beta      = track - nose                       deg; + speed vector right of the nose
    r_dot     = N_b*(beta - beta0) - N_r*r + N_d*(d - d0) - kap*N_d*(c - c0)
    nose_dot  = r
    d pedals (+ right), c collective (+ up)

Reads a pickle of the trace's rows after the last time reset (a list of dicts
with t, v_e, v_n, psi, out_pedals, out_collective, psidot, law), not the
197 MB JSON itself.

    python3 yaw_fit.py <rows.pkl> 200|250

Prints the best N_r, N_b, N_d, kap on a coarse grid, the rms of the nose on the
fitted part and on a held-out part, and the ratios the plan uses (pedal per
deg/s of turn, sideslip per deg/s with the pedals still).
"""
import pickle, sys, math, itertools
rows = pickle.load(open(sys.argv[1], 'rb'))
def w180(x):
    return (x + 180) % 360 - 180
def seg(t0, t1):
    out = []
    for r in rows:
        if t0 <= r['t'] <= t1 and r.get('law') == 'one':
            out.append((r['t'], math.degrees(math.atan2(r['v_e'], r['v_n'])) % 360, r['psi'], r['out_pedals'], -r['out_collective'], r['psidot']))
    return out
def run(s, Nr, Nb, Nd, kap, beta0, d0, c0, ret=False):
    t, chi, psi, d, c, r = s[0]
    nose, rate = psi, r
    err2, n, tr = 0.0, 0, []
    for i in range(1, len(s)):
        t1, chi, psi, d, c, _ = s[i]
        dt = t1 - t
        t = t1
        beta = w180(chi - nose)
        rdot = Nb * (beta - beta0) - Nr * rate + Nd * (d - d0) - kap * Nd * (c - c0)
        rate += rdot * dt
        nose = (nose + rate * dt) % 360
        e = w180(nose - psi)
        err2 += e * e
        n += 1
        if ret:
            tr.append((t, psi, nose, e))
    return math.sqrt(err2 / n), tr

name = sys.argv[2]
if name == '200':
    s = seg(180, 500)     # k_ball 0.3 and 0.6 sections, four 90 deg turns
    v = seg(500, 644)     # validation: k_ball 1.0 section
    base = dict(beta0=2.0, d0=0.098, c0=0.0)
else:
    s = seg(690, 860)
    v = seg(860, 932)
    base = dict(beta0=-0.1, d0=0.185, c0=0.207)
best = None
for Nr, Nb, Nd, kap in itertools.product((1.0, 1.5, 2.0, 2.5, 3.0), (0.5, 1.0, 1.5, 2.0, 3.0), (25, 35, 45, 55), (0.2, 0.3, 0.4, 0.5, 0.6)):
    e, _ = run(s, Nr, Nb, Nd, kap, **base)
    if best is None or e < best[0]:
        best = (e, Nr, Nb, Nd, kap)
print(name, 'best rms %.2f deg  N_r %.1f /s  N_b %.1f  N_d %.0f  kap %.2f' % best)
e, Nr, Nb, Nd, kap = best
print('   validation rms %.2f deg' % run(v, Nr, Nb, Nd, kap, **base)[0])
print('   steady pedal per deg/s %.4f ; sideslip per deg/s with pedals still %.2f s ; T_r %.2f s' % (Nr / Nd, Nr / Nb, 1 / Nr))
for alt in ((2.0, 1.5, 48, 0.3),):
    print('   hand values', alt, 'rms %.2f / %.2f' % (run(s, *alt, **base)[0], run(v, *alt, **base)[0]))
