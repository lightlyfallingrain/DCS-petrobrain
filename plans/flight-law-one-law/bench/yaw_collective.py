"""BL-B154 amendment 10 (plan 1.20), bench only: the nose and the collective at 150 km/h.

DCS World video game add-on; sanity only. Card 8 (2026-12-07) flew 150 km/h
over hills with the collective moving 0.6 to 1.2 within 10 s, and the nose
swung. This script

  1. fits a nose to a stretch of that flight by open-loop replay, with the
     pedals and the collective as flown:

         off    = sideslip - sideslip at rest (256000 / V^2 - 4.3 + trim)      deg
         target = (kap * c_lag + d0 - d) / slope        the sideslip off rest the
                                                        pedals and collective settle at
         off''  = -N_r * off' - N_D * slope * (off - target)
         d pedals (+ right), c collective (+ up), c_lag the collective tau_q behind,
         N_D 35 deg/s^2 per 1.0 of pedal (amendment 5's fit, taken as given)

     and the ball as flown at 150 km/h, by least squares on the yaw-quiet rows:
     ball = a * sideslip + b * collective + c (it centres at a sideslip that
     moves with the collective).

  2. replays the law's pedals in closed loop on that model, with the
     collective, the bank and the direction of flight as flown:

         as built      right pedal `rho_d(V)` per 1.0 of raise; pedals toward
                       a centred ball at `k_ball_pedal` /s per 1.0 of ball;
                       the yaw damping
         D10-4         the pedal per raise at the model's own ratio (the fit's;
                       0.46 measured at rest on card 8, 0.45 in the plan)
         D10-5         the pedals close on the sideslip off rest, in degrees
                       (`k_slip_pedal` /s per deg, and `k_slip_pedal_p` per
                       deg), in place of the ball
         frozen ball   the ball held at the value the trace shows through the
                       two windows where every cockpit reading stood still
                       (1063.5 to 1073.2 s and 1094.9 to 1122.1 s), as flown

Reads a pickle of the trace's rows (a list of dicts with t, psi, aoss, bank,
m_ias, out_pedals, out_collective, psidot, ball, eng40, law), not the 182 MB
JSON itself. The model explains about half of the flown swing on held-out
stretches: it gives directions and sensitivities, not sizes. It has no turns.

    python3 yaw_collective.py <rows.pkl | trace.jsonl>     (card 8's trace; the .jsonl is read directly, slowly)
"""
import itertools
import math
import pickle
import sys

G = 9.81
BALL_C = 0.03  # ball_centre
K_BALL = 0.3  # one_law.k_ball_pedal, /s per 1.0 of ball
K_DAMP = 0.03  # k_yaw_damp, pedal per deg/s
K_TURN_150 = 0.033  # one_law.k_turn_table at 150 km/h


def w180(x):
    return (x + 180.0) % 360.0 - 180.0


def rest_fn(v_kmh):
    v = max(150.0, min(320.0, v_kmh))
    return 256000.0 / (v * v) - 4.3


def load(path):
    if path.endswith('.jsonl'):
        import json
        raw = []
        with open(path) as f:
            for ln in f:
                try:
                    raw.append(json.loads(ln))
                except ValueError:
                    continue
    else:
        raw = pickle.load(open(path, 'rb'))
    return [r for r in raw if r.get('law') == 'one' and r.get('mode') == 'active' and r.get('ol_beta_rest') is not None]


def seg(rows, t0, t1):
    out = []
    for r in rows:
        if t0 <= r['t'] <= t1:
            v = r['m_ias']
            turn = math.degrees(G * math.tan(math.radians(r['bank'])) / max(v, 5.0))
            out.append(dict(t=r['t'], psi=r['psi'], aoss=r['aoss'], d=r['out_pedals'], c=-r['out_collective'],
                            r=r['psidot'], turn=turn, v_kmh=v * 3.6, ball=r['ball'],
                            rest=r['ol_beta_rest'], w=r['v_u']))
    return out


N_D = 35.0  # deg/s^2 per 1.0 of pedal (amendment 5's fit at 200 and 250 km/h; taken, not fitted here)


def open_loop(s, kap, tau_q, slope, d0, n_r):
    """The sideslip off rest of the model with the pedals and collective as flown."""
    off = s[0]['aoss'] - s[0]['rest']
    rate = 0.0
    c_lag = s[0]['c']
    t = s[0]['t']
    err2 = 0.0
    for x in s[1:]:
        dt = x['t'] - t
        t = x['t']
        c_lag += (x['c'] - c_lag) * min(1.0, dt / tau_q) if tau_q > 0.0 else x['c'] - c_lag
        target = (kap * c_lag + d0 - x['d']) / slope
        rate += (-n_r * rate - N_D * slope * (off - target)) * dt
        off += rate * dt
        e = off - (x['aoss'] - x['rest'])
        err2 += e * e
    return math.sqrt(err2 / (len(s) - 1))


def closed_loop(s, m, *, rho, rho_lag=0.0, k_ball=K_BALL, kb=(0.0082, 0.0586, -0.0200), k_slip=0.0, k_slip_p=0.0, frozen=()):
    """The law's pedals on the model. `frozen` = (t0, t1) windows where the
    ball reads its last live value. `rho_lag` > 0: the pedal goes with the
    collective that many seconds behind it (the torque's own lag). Returns
    the largest and rms sideslip off rest, the largest nose movement inside
    any 10 s, and the pedal range."""
    kap, tau_q, slope, d0, n_r = m
    off = s[0]['aoss'] - s[0]['rest']
    c_lag = s[0]['c']
    c_ped = s[0]['c']
    d = kap * c_lag + d0 - slope * off
    t = s[0]['t']
    c_last = c_ped
    off_rate = 0.0
    damp_last = 0.0
    turn_last = K_TURN_150 * s[0]['turn']
    p_last = k_slip_p * off
    ball_seen = kb[0] * (off + s[0]['rest']) + kb[1] * s[0]['c'] + kb[2]
    offs, noses, ts = [], [], []
    d_lo = d_hi = d
    for x in s[1:]:
        dt = x['t'] - t
        t = x['t']
        # The ball as flown at 150 km/h: it centres at a sideslip that moves
        # with the collective (yaw-quiet rows of card 8, least squares).
        ball = kb[0] * (off + x['rest']) + kb[1] * x['c'] + kb[2]
        if not any(a <= t <= b for a, b in frozen):
            ball_seen = ball
        c_ped += (x['c'] - c_ped) * min(1.0, dt / rho_lag) if rho_lag > 0.0 else x['c'] - c_ped
        dd = rho * (c_ped - c_last)
        c_last = c_ped
        dd += dt * k_ball * (ball_seen - BALL_C)
        dd += dt * k_slip * off
        p = k_slip_p * off
        dd += p - p_last
        p_last = p
        # The direction of flight as flown; the nose is that less the sideslip.
        # Its rate beyond what the bank explains is minus the model's own
        # sideslip rate (calm air, the direction of flight turning with the bank).
        nose = x['psi'] + (x['aoss'] - x['rest']) - off
        damp = K_DAMP * off_rate
        dd += damp - damp_last
        damp_last = damp
        turn = K_TURN_150 * x['turn']
        dd += turn - turn_last
        turn_last = turn
        dd = max(-0.8 * dt, min(0.8 * dt, dd))
        d = max(-1.0, min(1.0, d + dd))
        d_lo, d_hi = min(d_lo, d), max(d_hi, d)
        c_lag += (x['c'] - c_lag) * min(1.0, dt / tau_q) if tau_q > 0.0 else x['c'] - c_lag
        target = (kap * c_lag + d0 - d) / slope
        off_rate += (-n_r * off_rate - N_D * slope * (off - target)) * dt
        off += off_rate * dt
        offs.append(off)
        noses.append(nose)
        ts.append(t)
    swing = 0.0
    j = 0
    for i in range(len(ts)):
        while ts[i] - ts[j] > 10.0:
            j += 1
        win = [w180(n - noses[j]) for n in noses[j:i + 1]]
        swing = max(swing, max(win) - min(win))
    return dict(max_off=max(abs(o) for o in offs), rms_off=math.sqrt(sum(o * o for o in offs) / len(offs)),
                swing10=swing, d_lo=d_lo, d_hi=d_hi)


def flown(s):
    offs = [x['aoss'] - x['rest'] for x in s]
    swing, j = 0.0, 0
    for i in range(len(s)):
        while s[i]['t'] - s[j]['t'] > 10.0:
            j += 1
        win = [w180(x['psi'] - s[j]['psi']) for x in s[j:i + 1]]
        swing = max(swing, max(win) - min(win))
    cs = [x['c'] for x in s]
    return dict(max_off=max(abs(o) for o in offs), rms_off=math.sqrt(sum(o * o for o in offs) / len(offs)),
                swing10=swing, d_lo=min(x['d'] for x in s), d_hi=max(x['d'] for x in s), c_lo=min(cs), c_hi=max(cs))


def solve3(a, b):
    """Gauss elimination, 3 x 3."""
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for i in range(3):
        p = max(range(i, 3), key=lambda k: abs(m[k][i]))
        m[i], m[p] = m[p], m[i]
        for k in range(i + 1, 3):
            f = m[k][i] / m[i][i]
            for j in range(i, 4):
                m[k][j] -= f * m[i][j]
    x = [0.0] * 3
    for i in (2, 1, 0):
        x[i] = (m[i][3] - sum(m[i][j] * x[j] for j in range(i + 1, 3))) / m[i][i]
    return x


def line(name, r):
    print('  %-58s sideslip off rest max %5.1f rms %4.1f deg | nose moves at most %5.1f deg in 10 s | pedals %.2f..%.2f'
          % (name, r['max_off'], r['rms_off'], r['swing10'], r['d_lo'], r['d_hi']))


def main():
    rows = load(sys.argv[1])
    # The ball against the sideslip and the collective at 150 km/h: live,
    # yaw-quiet rows (turn rate under 0.3 deg/s, bank under 3 deg), least squares.
    acc = [[0.0] * 3 for _ in range(3)]
    rhs = [0.0] * 3
    n = 0
    for r in rows:
        if 140 <= r['m_ias'] * 3.6 <= 160 and abs(r['bank']) < 3 and abs(r['psidot']) < 0.3 \
                and not (1063.5 <= r['t'] <= 1073.2 or 1094.9 <= r['t'] <= 1122.1):
            f = (r['aoss'], -r['out_collective'], 1.0)
            for i in range(3):
                rhs[i] += f[i] * r['ball']
                for j in range(3):
                    acc[i][j] += f[i] * f[j]
            n += 1
    kb = solve3(acc, rhs)
    print('ball = %.4f x sideslip %+.4f x collective %+.4f (n %d): centred at a sideslip of %.1f %+.1f x collective deg'
          % (kb[0], kb[1], kb[2], n, (BALL_C - kb[2]) / kb[0], -kb[1] / kb[0]))

    fit = seg(rows, 800.0, 960.0)
    val = seg(rows, 960.0, 1060.0)
    val2 = seg(rows, 1180.0, 1360.0)
    best = None
    grid = ((0.34, 0.40, 0.46, 0.52, 0.58), (0.0, 0.5, 1.0, 2.0, 3.0), (0.008, 0.012, 0.016, 0.020, 0.026),
            (0.07, 0.08, 0.09, 0.10), (0.6, 1.0, 1.5, 2.2))
    for kap, tau_q, slope, d0, n_r in itertools.product(*grid):
        e = open_loop(fit, kap, tau_q, slope, d0, n_r)
        if best is None or e < best[0]:
            best = (e, kap, tau_q, slope, d0, n_r)
    e, kap, tau_q, slope, d0, n_r = best
    m = (kap, tau_q, slope, d0, n_r)
    print('fit 800-960 s: rms %.2f deg  pedal per 1.0 of collective %.2f, %.1f s behind it; %.3f of pedal per deg; d0 %.2f; N_r %.1f /s'
          % best)
    print('   held out 960-1060 s: rms %.2f deg; 1180-1360 s: rms %.2f deg (the flown sideslip off rest: rms %.1f and %.1f deg)'
          % (open_loop(val, *m), open_loop(val2, *m), flown(val)['rms_off'], flown(val2)['rms_off']))
    print('   the same with no lag of the torque (tau 0), best of the grid: rms %.2f deg on the fit'
          % min(open_loop(fit, k, 0.0, sl, d, nr) for k, sl, d, nr in itertools.product(grid[0], grid[2], grid[3], grid[4])))
    print('   sideslip at rest per 1.0 of pedal: %.0f deg; the nose\'s own period %.1f s'
          % (1.0 / slope, 2.0 * math.pi / math.sqrt(N_D * slope)))

    cand = dict(rho=kap, rho_lag=tau_q, k_ball=0.0, k_slip=0.012, k_slip_p=0.015)
    for name, t0, t1, frozen in (('live, 800 to 1060 s (no frozen reading)', 800.0, 1060.0, ()),
                                 ('live, 1180 to 1360 s', 1180.0, 1360.0, ()),
                                 ('with the two frozen windows, 1040 to 1135 s', 1040.0, 1135.0,
                                  ((1063.5, 1073.2), (1094.9, 1122.1)))):
        s = seg(rows, t0, t1)
        f = flown(s)
        print('-- %s; collective %.2f..%.2f' % (name, f['c_lo'], f['c_hi']))
        line('flown', f)
        line('as built on the model (0.28 at once, ball)', closed_loop(s, m, rho=0.28, kb=kb, frozen=frozen))
        if frozen:
            line('as built, the ball live throughout', closed_loop(s, m, rho=0.28, kb=kb))
            line('D10-6 only (the ball not read while it stands still)', closed_loop(s, m, rho=0.28, kb=kb, k_ball=0.0))
        line('ratio %.2f at once, ball' % kap, closed_loop(s, m, rho=kap, kb=kb, frozen=frozen))
        line('D10-4 only (ratio %.2f, %.1f s behind; ball)' % (kap, tau_q),
             closed_loop(s, m, rho=kap, rho_lag=tau_q, kb=kb, frozen=frozen))
        for ki, kp in ((0.004, 0.0), (0.012, 0.0), (0.012, 0.015), (0.02, 0.02)):
            line('D10-5 only (0.28 at once; k_slip %.3f, p %.3f)' % (ki, kp),
                 closed_loop(s, m, rho=0.28, k_ball=0.0, k_slip=ki, k_slip_p=kp))
        line('as built in amendment 10 (0.45 at once; k_slip 0.012, p 0.015)',
             closed_loop(s, m, rho=0.45, k_ball=0.0, k_slip=0.012, k_slip_p=0.015))
        for ki, kp in ((0.006, 0.008), (0.012, 0.015), (0.02, 0.02), (0.03, 0.03)):
            line('D10-4 + D10-5 (k_slip %.3f, p %.3f)' % (ki, kp),
                 closed_loop(s, m, rho=kap, rho_lag=tau_q, k_ball=0.0, k_slip=ki, k_slip_p=kp))
        # The model's own error: the true aircraft off the fitted one.
        for kk in (kap - 0.08, kap + 0.08):
            line('amendment 10, the true ratio %.2f' % kk, closed_loop(s, (kk, tau_q, slope, d0, n_r), **cand))
        for tq in (1.0, 3.0):
            line('amendment 10, the true lag %.1f s' % tq, closed_loop(s, (kap, tq, slope, d0, n_r), **cand))
        for sl in (slope * 0.7, slope * 1.4):
            line('amendment 10, %.0f deg per 1.0 of pedal' % (1.0 / sl), closed_loop(s, (kap, tau_q, sl, d0, n_r), **cand))
        for nr in (n_r * 0.6, n_r * 1.6):
            line('amendment 10, yaw damping of the airframe %.1f /s' % nr, closed_loop(s, (kap, tau_q, slope, d0, nr), **cand))


if __name__ == '__main__':
    main()
