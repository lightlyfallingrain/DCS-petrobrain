"""BL-B154 amendment 10 (plan 1.20): ground that asks for the performance end.

DCS World video game add-on. A plan-level bench, not the law and not the toy
plant. It reuses `ground_line.py` (amendment 9: the ported generator, the
ground line, the need ahead, the speed the ground allows, the point aircraft)
and adds what card 8 showed and what 1.20 changes:

  as built (card 8)
    top8   the height plan's climb is bounded by `routine_climb_rate_mps`, 8 m/s
    pace08 the speed goal the ground sets is approached at the routine 0.8 m/s2
    shed   with the collective at its top and the floor's need bound, the
           sharing takes the wanted deceleration away (flown: card 8b, t 318 s
           on; `ol_share` 1.0, `ol_a_f` 0.000). Modelled as that, all or nothing
    wcap   no floor need is asked while he climbs faster than 12 m/s (as built)

  amendment 10
    D10-1  the plan's climb bound = clamp(what the ground ahead needs,
           routine 8 m/s, the sane-values ceiling 25 m/s; U95)
    D10-2  the slowing pace = clamp((speed flown - speed the ground allows) /
           T_SLOW, routine 0.8 m/s2, performance 1.5 m/s2)
    D10-3  a deceleration the ground asks for is not shed: it is what lends height

The recorded profiles are DCS's own ground under the flown track, read from
the card 8 traces (`m_alt - m_agl` against the distance flown, every 50 m):
card 8b row 10 from t 262 s to the crest, and the last 39 s of card 8.

The aircraft is `ground_line.py`'s point with one change: it climbs 10 m/s at
200 km/h and below (measured on card 8b; `CLIMB_200=8` gives amendment 9's).
It is weaker than the real aircraft: as built it ends in the ground on the row
the flight survived at 13 m. Read the differences between rows, not the sizes.

Usage:  python3 ground_perf.py
"""

from __future__ import annotations

import math
import os
from typing import Callable

import ground_line as gl

# one_law.climb_sane_max_mps: U95 (2026-12-07, "whatever climb the aircraft can deliver") made the
# climb's top a sane-values ceiling, 25 m/s, not a performance limit; the plan's first cut, 12 m/s
# (= protective_w_cap_mps), is kept as a row below. Superseded 2026-12-07 (U95): PERF_CLIMB = 12.0.
PERF_CLIMB = 25.0
PERF_SLOW = 1.5  # one_law.perf_slow_accel_mps2 (first cut)
T_SLOW = 10.0  # one_law.ground_slow_time_s (first cut)
J_SPEED = 1.0  # one_law.jerk_speed_mps3
W_CAP = 12.0  # protective_w_cap_mps
CLIMB_200 = float(os.environ.get("CLIMB_200", "10"))

CARD8B = [(0, 393.3), (51, 402.2), (102, 411.7), (151, 421.1), (200, 429.5), (252, 437.9), (302, 444.4),
          (351, 449.3), (400, 454.8), (452, 459.1), (501, 460.4), (550, 453.8), (602, 447.4), (651, 445.2),
          (702, 444.9), (751, 443.7), (800, 438.9), (851, 436.1), (901, 432.8), (952, 427.9), (1001, 423.4),
          (1051, 419.3), (1101, 417.0), (1151, 418.1), (1201, 419.1), (1251, 411.5), (1301, 401.9),
          (1351, 392.3), (1401, 404.9), (1451, 419.5), (1503, 434.5), (1552, 443.4), (1602, 451.3),
          (1651, 449.6), (1702, 439.4), (1751, 433.5), (1800, 427.3), (1852, 426.4), (1901, 429.4),
          (1950, 432.4), (2003, 441.4), (2051, 451.4), (2103, 462.2), (2151, 484.2), (2202, 511.2),
          (2251, 511.6), (2302, 509.7), (2350, 509.0), (2401, 508.4), (2451, 503.0), (2501, 498.8),
          (2550, 515.9), (2602, 528.5), (2650, 538.8), (2702, 551.7), (2751, 541.5), (2802, 536.4),
          (2852, 544.0), (2902, 556.1), (2951, 566.1), (3000, 577.0), (3052, 590.0), (3102, 592.9),
          (3152, 587.7), (3200, 583.6), (3252, 590.1), (3301, 596.2), (3351, 602.8), (3401, 609.4),
          (3451, 613.2), (3501, 622.5), (3552, 631.2), (3602, 629.9), (3652, 644.0), (3702, 666.0),
          (3752, 684.3), (3802, 703.5), (3851, 722.8), (3902, 746.5), (3951, 763.5), (4002, 784.2),
          (4051, 801.4), (4101, 817.8), (4150, 829.2), (4202, 839.3), (4252, 848.6), (4302, 860.2),
          (4352, 867.8), (4402, 879.1), (4451, 887.3), (4502, 888.4), (4552, 877.6), (4602, 865.7)]
CARD8A = [(0, 251.1), (51, 243.0), (102, 234.0), (152, 225.3), (202, 217.9), (250, 213.2), (302, 210.6),
          (351, 208.9), (401, 210.2), (452, 211.8), (502, 216.5), (550, 218.8), (600, 223.1), (652, 229.8),
          (702, 240.8), (751, 254.7), (801, 268.7), (853, 282.8), (900, 292.0), (952, 298.2), (1001, 302.6),
          (1052, 307.1), (1101, 311.3), (1151, 313.7), (1202, 315.6), (1252, 317.3), (1301, 319.7),
          (1353, 322.0), (1402, 322.2), (1450, 322.9), (1502, 323.9), (1551, 323.0), (1601, 319.9),
          (1653, 315.5), (1701, 307.8), (1751, 295.8), (1801, 284.7), (1852, 288.9), (1901, 295.5),
          (1951, 298.4), (2002, 300.7), (2052, 308.2), (2100, 318.7), (2151, 330.6), (2202, 342.1),
          (2252, 351.0), (2300, 357.3), (2350, 358.4), (2401, 363.8), (2451, 365.2), (2501, 370.7),
          (2552, 382.3), (2602, 391.9), (2652, 401.4), (2700, 408.7)]


def climb_top(v: float) -> float:
    """What the collective gives in a steady climb, m/s: 10 m/s at 200 km/h and
    below (card 8b, t 322 to 328 s: collective at its top, 202 km/h steady,
    10.1 to 10.3 m/s, rotor 89.8 %), 6.2 m/s at 250 km/h (card 3). `ground_line.py`
    has 8 m/s at 200 km/h, the plan's own top, which the aircraft was never asked
    to beat before card 8. `CLIMB_200=8` in the environment gives that aircraft."""
    kmh = v * 3.6
    return CLIMB_200 - gl.clamp((kmh - 200.0) / 50.0, 0.0, 1.0) * (CLIMB_200 - 6.2)


def ground_need_rate(pts: list[tuple[float, float]], g_ref: float, v: float, lead: float) -> float:
    """D10-1. The climb rate that follows the ground ahead: the steepest rise
    from the ground he is over to a point ahead, taken `lead` seconds early.
    Zero on flat and falling ground: a goal is not terrain."""
    need = 0.0
    for d, t in pts:
        tau = d / v
        if tau > 0.0:
            need = max(need, (t - g_ref) / max(tau - lead, gl.TAU_MIN))
    return need


def run(profile: Callable[[float], float], length_m: float, v_kmh: float, c_goal: float, *,
        asl0: float | None = None, w0: float = 0.0, top_need: bool = False, slow_need: bool = False,
        shed: bool = True, reach_m: float = 1000.0, step_m: float = 200.0, relay_age_s: float = 1.5,
        perf_climb: float = PERF_CLIMB, perf_slow: float = PERF_SLOW, t_slow: float = T_SLOW) -> dict[str, float]:
    v_goal = v_kmh / 3.6
    v = v_goal
    s = 0.0
    asl = profile(0.0) + c_goal if asl0 is None else asl0
    w = w0
    lift = gl.LOSS * w0
    a_f = 0.0
    ref = [asl, w0, 0.0]
    mode = "follow"
    datum = profile(0.0)
    relay: list[tuple[float, float]] = []
    relay_t = -1e9
    history: list[tuple[float, float]] = []
    f_eff = min(gl.FLOOR, c_goal)
    out = {"min_agl": 1e9, "min_at": 0.0, "max_agl": -1e9, "under_floor_s": 0.0, "min_kmh": 1e9,
           "max_w": 0.0, "max_top": 0.0, "max_slow": 0.0, "shed_s": 0.0, "bind_s": 0.0, "end_kmh": 0.0,
           "perf_h_s": 0.0, "perf_v_s": 0.0}
    t = 0.0
    while s < length_m:
        history.append((t, s))
        if t - relay_t >= 1.0:
            relay_t = t
            s_old = s
            for ht, hs in reversed(history):
                if t - ht >= relay_age_s:
                    s_old = hs
                    break
            relay = [(s_old + k * step_m, profile(s_old + k * step_m)) for k in range(1, int(reach_m / step_m) + 1)]
        g0 = profile(s)
        pts = [(sa - s, tt) for sa, tt in relay if sa - s > 0.0]
        lead = gl.LEAD_S
        v_rise = gl.RISE_SHARE * gl.V_HI
        e0 = gl.ground_line(pts, g0, v, 0.0, v_rise, lead)
        e1 = gl.ground_line(pts, g0, v, gl.AHEAD_S, v_rise, lead)
        band = gl.BAND * c_goal
        # D10-1: the plan's climb bound follows what the ground ahead needs.
        v_hi = gl.V_HI
        if top_need:
            v_hi = gl.clamp(ground_need_rate(pts, g0, v, lead), gl.V_HI, perf_climb)
        if v_hi > gl.V_HI + 1e-6:
            out["perf_h_s"] += gl.DT
        out["max_top"] = max(out["max_top"], v_hi)
        if mode == "hold" and abs(e0 - datum) > band:
            mode = "follow"
        goal_rate = 0.0
        if mode == "follow":
            datum = e0
            goal_rate = gl.clamp((e1 - e0) / gl.AHEAD_S, gl.V_LO, v_hi)
            if goal_rate < 0.0:
                goal_rate = gl.clamp(min(e1 - e0, 0.0), gl.V_LO, 0.0)
        goal = datum + c_goal
        e = goal - ref[0]
        if mode == "follow" and abs(e) <= gl.RELEASE * band and abs(ref[1]) <= gl.SETTLE \
                and abs(goal_rate) <= gl.SETTLE and abs(e1 - e0) <= gl.RELEASE * band:
            mode = "hold"
        a_max = gl.a_max_height(v * 3.6)
        way = ref[1] if ref[1] != 0.0 else e
        gap = (ref[0] - asl) * (1.0 if way >= 0.0 else -1.0)
        wait = gl.wait_factor(gap, gl.LEAD_H)
        if way * e < 0.0:
            wait = 1.0
        row_hi = max(v_hi - max(goal_rate, 0.0), 0.0)
        row_lo = min(gl.V_LO - min(goal_rate, 0.0), 0.0)
        ref = gl.advance(ref, e, goal_rate, row_lo, row_hi, a_max, gl.J_H, gl.DT, wait)
        a_u = ref[2] * wait + gl.K_VS * (ref[1] - w) + gl.K_ALT * (ref[0] - asl)
        a_u = gl.clamp(a_u, -gl.A_DOWN, gl.A_UP)
        h = asl - g0
        lag = gl.NEED_LAG_S
        a_need = 0.0
        if w <= W_CAP:
            a_need = max(gl.floor_need(h, w, f_eff * (1.0 - gl.DIP)), gl.need_ahead(pts, g0, asl, w, v, f_eff, lag))
        a_lo = gl.floor_bound(a_need)
        binds = a_lo > a_u
        if binds:
            a_u = a_lo
            out["bind_s"] += gl.DT
        # D9-6 as answered: the speed the ground allows, never under 100 km/h.
        sa = min(gl.speed_allowed(pts, asl, v, f_eff * (1.0 - gl.RELIEF), lag),
                 gl.speed_allowed(pts, asl, v, c_goal * (1.0 - gl.BAND), lag))
        v_flown = min(v_goal, max(sa, gl.GIVE_FLOOR_ANSWERED))
        # D10-2: the pace of the slowing follows how far he is above that speed.
        pace = gl.SPEED_ACC
        if slow_need and v_flown < v_goal:
            pace = gl.clamp((v - v_flown) / t_slow, gl.SPEED_ACC, perf_slow)
        if pace > gl.SPEED_ACC + 1e-6:
            out["perf_v_s"] += gl.DT
        out["max_slow"] = max(out["max_slow"], pace if v_flown < v else 0.0)
        a_f_want = gl.clamp((v_flown - v) / 2.0, -pace, gl.SPEED_ACC)
        # As built: when the collective alone cannot give the lift asked, the
        # sharing takes the wanted deceleration away (D10-3 keeps it).
        # `M.share_lift`: one factor k for every wanted acceleration that has
        # slack; with the floor's need bound the climb has none, so k is 1.
        # Modelled as flown (card 8b, t 318 s on): the whole deceleration goes
        # once the collective is at its top with the floor's need bound.
        at_top = lift >= gl.LOSS * climb_top(v) - 0.05
        if shed and binds and at_top and a_f_want < 0.0:
            a_f_want = 0.0
            out["shed_s"] += gl.DT
        a_f += gl.clamp(a_f_want - a_f, -J_SPEED * gl.DT, J_SPEED * gl.DT)
        top = gl.LOSS * (climb_top(v) + v * max(-a_f, 0.0) / gl.G)
        lift_cmd = gl.clamp(a_u + gl.LOSS * w, -gl.LOSS * 12.0, top)
        lift += gl.clamp(lift_cmd - lift, -gl.LIFT_JERK * gl.DT, gl.LIFT_JERK * gl.DT)
        w += (lift - gl.LOSS * w) * gl.DT
        asl += w * gl.DT
        v += a_f * gl.DT
        s += v * gl.DT
        t += gl.DT
        h = asl - profile(s)
        if h < out["min_agl"]:
            out["min_agl"], out["min_at"] = h, s
        out["max_agl"] = max(out["max_agl"], h)
        if h < f_eff * (1.0 - gl.RELIEF):
            out["under_floor_s"] += gl.DT
        out["min_kmh"] = min(out["min_kmh"], v * 3.6)
        out["max_w"] = max(out["max_w"], w)
    out["end_kmh"] = v * 3.6
    return out


def show(name: str, r: dict[str, float]) -> None:
    print(f"{name:66s} AGL {r['min_agl']:6.1f} (at {r['min_at']:5.0f} m) ..{r['max_agl']:6.1f}  under45 {r['under_floor_s']:5.1f}s"
          f"  slowest {r['min_kmh']:5.1f}  w {r['max_w']:4.1f}  plan top {r['max_top']:4.1f}  pace {r['max_slow']:3.1f}"
          f"  shed {r['shed_s']:4.1f}s  need bound {r['bind_s']:4.1f}s  perf h/v {r['perf_h_s']:4.1f}/{r['perf_v_s']:4.1f}s")


VARIANTS = (
    ("as built (top 8, pace 0.8, shed)", dict()),
    ("+ D10-1 only (climb by need)", dict(top_need=True)),
    ("+ D10-2 only (pace by need)", dict(slow_need=True)),
    ("+ D10-3 only (slowing not shed)", dict(shed=False)),
    ("D10-1 + D10-2 (still shed)", dict(top_need=True, slow_need=True)),
    ("amendment 10 (D10-1, D10-2, D10-3)", dict(top_need=True, slow_need=True, shed=False)),
)


def main() -> None:
    p8b = gl.piecewise([(float(a), b) for a, b in CARD8B])
    p8a = gl.piecewise([(float(a), b) for a, b in CARD8A])
    print("-- card 8b row 10, 'altitude 60', 250 km/h, from t 262 s (flown: 13 m lowest on the crest, slowest 201 km/h)")
    for name, kw in VARIANTS:
        show(name, run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7, **kw))
    show("amendment 10, look-ahead 2000 m", run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7, top_need=True,
                                                slow_need=True, shed=False, reach_m=2000))
    for ps in (1.2, 1.5, 2.5):
        show(f"amendment 10, performance pace {ps} m/s2", run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7,
                                                             top_need=True, slow_need=True, shed=False, perf_slow=ps))
    for ts in (5.0, 20.0):
        show(f"amendment 10, slow time {ts:.0f} s", run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7, top_need=True,
                                                         slow_need=True, shed=False, t_slow=ts))
    for pc in (10.0, 12.0, 15.0):
        show(f"amendment 10, performance climb {pc:.0f} m/s", run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7,
                                                                 top_need=True, slow_need=True, shed=False, perf_climb=pc))
    for kmh in (150, 200):
        show(f"card 8b ground at {kmh} km/h, as built", run(p8b, 4600, kmh, 60, asl0=522.6, w0=-2.7))
        show(f"card 8b ground at {kmh} km/h, amendment 10", run(p8b, 4600, kmh, 60, asl0=522.6, w0=-2.7,
                                                                top_need=True, slow_need=True, shed=False))
    print("-- card 8, last 39 s, 'altitude 60', 250 km/h (data ends at 86 m, climbing 8 m/s)")
    for name, kw in (VARIANTS[0], VARIANTS[-1]):
        show(name, run(p8a, 2700, 250, 60, asl0=329.3, w0=-2.2, **kw))
    print("-- amendment 9's toy ground, 'altitude 50': as built / amendment 10")
    flat = gl.piecewise([(0, 0), (6000, 0)])
    roll = lambda s: 4.0 * math.sin(2.0 * math.pi * s / 800.0)  # noqa: E731
    rise30 = gl.piecewise([(0, 0), (3000, 0), (3300, 30), (6000, 30)])
    ridge60 = gl.piecewise([(0, 0), (3000, 0), (3400, 60), (3800, 0), (6000, 0)])
    ridge150 = gl.piecewise([(0, 0), (3000, 0), (3800, 150), (4600, 0), (7000, 0)])
    flank15 = gl.piecewise([(0, 0), (2000, 0), (8000, 900), (11000, 900)])
    flank25 = gl.piecewise([(0, 0), (2000, 0), (6000, 1000), (9000, 1000)])
    flank35 = gl.piecewise([(0, 0), (2000, 0), (5000, 1050), (8000, 1050)])
    for name, prof, length, c in (("flat", flat, 6000, 50), ("rolling +-4 m", roll, 8000, 100),
                                  ("30 m rise", rise30, 6000, 100), ("60 m ridge", ridge60, 6000, 50),
                                  ("150 m ridge", ridge150, 7000, 50), ("15 % flank", flank15, 11000, 50),
                                  ("25 % flank", flank25, 9000, 50), ("35 % flank", flank35, 8000, 50)):
        for kmh in (150, 200, 250):
            show(f"{name}, 'altitude {c}', {kmh} km/h, as built", run(prof, length, kmh, c))
            show(f"{name}, 'altitude {c}', {kmh} km/h, amendment 10", run(prof, length, kmh, c, top_need=True,
                                                                          slow_need=True, shed=False))


if __name__ == "__main__":
    main()
