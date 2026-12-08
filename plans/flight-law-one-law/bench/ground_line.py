"""BL-B154 amendment 9 (plan 1.19): the ground line, on paper.

DCS World video game add-on. A plan-level bench, not the law and not the toy
plant: it ports the one law's generator (`advance_reference`, `stop_distance`,
`wait_factor`, `floor_need`, `floor_bound` of `flight_law_one.lua`) and adds the
candidate functions of 1.19 (D9-2 the ground line, D9-3 the mode, D9-4 the plan
in sea-level height, D9-5 the need from the floor line ahead, D9-6 the speed the
ground allows). The aircraft is a point with a lift that moves at the
collective's pace, loses 0.5 m/s2 per m/s of vertical speed (1.16) and tops out
at a climb rate by speed (8 m/s at 200 km/h and below, 6.2 m/s at 250 km/h:
cards 3 and 6). It answers sizing questions only: how early, how low, how fast.

Usage:
  python3 ground_line.py toy
  python3 ground_line.py store <syria-full.sqlite> <world-model/src> [heading_deg ...]

D9-6 runs as answered (U90, U91, answered again 2026-12-07: one 100 km/h lower
bound for the set height and the floor alike); `answered=False` gives the form first written
(50 km/h delta, 100 km/h floor), kept for the superseded rows of plan 1.19 (5).

The store is the world-model's SRTM grid (500 m samples, external data, not
DCS's own terrain): the profile is read at run time and never written here.
"""

from __future__ import annotations

import math
import os
import sys
from typing import Callable

G = 9.81
DT = 0.04

# Numbers in force (flight_profile.lua), with their names there.
V_HI = 8.0  # routine_climb_rate_mps
V_LO = -8.0  # routine_descent_rate_mps
J_H = 1.1  # one_law.jerk_height_mps3
END_SHARE = 2.0  # one_law.gen_end_share
LEAD_H = 5.0  # one_law.lead_height_m
WAIT_FROM = 0.8  # one_law.lead_wait_from
K_VS = 0.3  # k_vs_error
K_ALT = 0.05  # k_alt_error
A_DOWN = 0.3 * G  # a_u_d_down_max_g
A_UP = 1.0 * G  # a_u_d_up_max_g
CAP = 5.0  # protective_accel_cap_mps2
A_REF = 1.0  # alt_accel_cap_mps2
FLOOR = 50.0  # limits.floor_agl_m
DIP = 0.05  # floor_dip_tolerance_frac
RELIEF = 0.10  # floor_relief_deadband_frac
BAND = 0.10  # terrain_follow_deadband_frac
RELEASE = 0.3  # terrain_follow_release_frac
SETTLE = 1.0  # terrain_follow_settle_mps
LEAD_S = 2.0  # terrain_lead_s
TAU_MIN = 1.0  # terrain_tau_min_s
LIFT_JERK = 2.2  # lift cell x collective pace (1.12)
LOSS = 0.5  # lift lost per m/s of vertical speed (1.16)
SPEED_ACC = 0.8  # one_law.speed_accel_cap_mps2
GIVE_MAX = 50.0 / 3.6  # speed_give_max_delta_kmh (superseded for the one law, U90/U91)
GIVE_FLOOR = 100.0 / 3.6  # speed_give_floor_kmh (today's law; superseded for the one law)
# U90/U91 answered again (user, 2026-12-07: "OK to slow down to 100 km/h for
# terrain clearance. Below that lift is increasingly used to maintain altitude
# and climb rate decreases."): the speed goal flown comes down no further than
# 100 km/h for the set height and the floor alike; no delta cap. Was 140 km/h
# (2026-12-06). Answered a third time 2026-12-08 (amendment 12a, plan 1.22
# D12-9): 135 km/h, `one_law.best_climb_kmh`. `BENCH_BOUND_KMH` in the
# environment re-runs another bound (100 for the 2026-12-07 table).
GIVE_FLOOR_ANSWERED = float(os.environ.get("BENCH_BOUND_KMH", "135")) / 3.6
# New in 1.19, first cuts.
RISE_SHARE = 0.5  # one_law.ground_rise_share
NEED_LAG_S = 0.6  # one_law.ground_need_lag_s: half the 1.25 s a raise of 0.5 takes
AHEAD_S = 1.0  # one_law.ground_rate_ahead_s


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def a_max_height(v_kmh: float) -> float:
    """alt_accel_cap 1.0 x the low-speed schedule, rising to 2.0 at 200 km/h."""
    g_s = 0.3 + 0.7 * clamp(v_kmh / 150.0, 0.0, 1.0)
    a = 1.0 * g_s
    return a + clamp((v_kmh - 150.0) / 50.0, 0.0, 1.0) * 1.0


def stop_distance(v: float, a_max: float, j: float, t_g: float) -> float:
    if v <= 0.0:
        return 0.0
    a_b = min(a_max, math.sqrt(j * v))
    return v * v / (2.0 * a_b) + v * (END_SHARE * t_g + a_b / (2.0 * j))


def advance(ref: list[float], e: float, goal_rate: float, v_lo: float, v_hi: float,
            a_max: float, j: float, dt: float, pace: float) -> list[float]:
    x, v, a = ref
    v_max = max(v_hi, -v_lo, 0.0)
    t_g = min(a_max, math.sqrt(j * v_max)) / j if v_max > 0.0 else a_max / j
    v_cap = max(v_hi if e >= 0.0 else -v_lo, 0.0)
    dist = abs(e)
    lo, hi = 0.0, v_cap
    if stop_distance(v_cap, a_max, j, t_g) <= dist:
        lo = v_cap
    else:
        for _ in range(30):
            mid = 0.5 * (lo + hi)
            if stop_distance(mid, a_max, j, t_g) <= dist:
                lo = mid
            else:
                hi = mid
    v_des = math.copysign(lo, e) + goal_rate
    a_des = clamp((v_des - v) / t_g, -a_max, a_max)
    a = a + clamp(a_des - a, -j * dt * pace, j * dt * pace)
    v = v + a * dt * pace
    return [x + v * dt * pace, v, a]


def wait_factor(ahead: float, lead: float) -> float:
    return clamp((lead - ahead) / ((1.0 - WAIT_FROM) * lead), 0.0, 1.0)


def floor_need(h_agl: float, w: float, line: float) -> float:
    if w >= 0.0:
        return 0.0
    left = h_agl - line
    if left <= 0.0:
        return CAP
    return min(CAP, w * w / (2.0 * max(left, 0.01)))


def floor_bound(a_need: float) -> float:
    return a_need - A_DOWN * max(0.0, 1.0 - a_need / A_REF)


# ---- 1.19 candidates -------------------------------------------------------

def ground_line(points: list[tuple[float, float]], g0: float, v: float, shift: float,
                v_rise: float, lead: float) -> float:
    """D9-2. The lowest ground datum, `shift` seconds from now, from which a
    climb at `v_rise` still passes over every point ahead. `points` = (d, T) on
    the track, d from the aircraft now."""
    here = g0
    if shift > 0.0:
        d_s = v * shift
        lo_d, lo_t = 0.0, g0
        for d, t in sorted(points):
            if d >= d_s:
                here = lo_t + (t - lo_t) * (d_s - lo_d) / max(d - lo_d, 1e-6)
                break
            lo_d, lo_t = d, t
        else:
            here = lo_t
    e = here
    for d, t in points:
        tau = d / v - shift
        if tau > 0.0:
            e = max(e, t - v_rise * max(tau - lead, 0.0))
    return e


def need_ahead(points: list[tuple[float, float]], g0: float, asl: float, w: float,
               v: float, f_eff: float, lead: float) -> float:
    """D9-5. The upward acceleration, held from now, that puts him on the
    floor line over each point ahead when he gets there."""
    need = 0.0
    for d, t in points:
        if d <= 0.0:
            continue
        tau = max(d / v - lead, TAU_MIN)
        need = max(need, 2.0 * (t + f_eff * (1.0 - RELIEF) - asl - w * tau) / (tau * tau))
    return min(CAP, need)


def speed_allowed(points: list[tuple[float, float]], asl: float, v: float,
                  clear: float, lead: float) -> float:
    """D9-6. The speed at which the plan's own climb rate follows the steepest
    line from here to the floor line over a point ahead."""
    gamma = 0.0
    for d, t in points:
        if d <= 0.0:
            continue
        gamma = max(gamma, (t + clear - asl) / max(d - v * lead, v * TAU_MIN))
    if gamma <= 0.0:
        return math.inf
    return V_HI / gamma


def climb_top(v: float) -> float:
    """What the collective gives in a steady climb, m/s (cards 3 and 6)."""
    kmh = v * 3.6
    return 8.0 - clamp((kmh - 200.0) / 50.0, 0.0, 1.0) * 1.8


def run(profile: Callable[[float], float], length_m: float, v_kmh: float, c_goal: float,
        *, reach_m: float = 1000.0, step_m: float = 200.0, relay_age_s: float = 1.5,
        ahead: bool = True, give: bool = True, eng_factor: float = 1.0,
        look: bool = True, ahead_s: float = AHEAD_S, give_goal: bool = True,
        cap50: bool = False, clock_goal: bool = True,
        low_band: bool = False, answered: bool = True) -> dict[str, float]:
    v_goal = v_kmh / 3.6
    v = v_goal
    s = 0.0
    asl = profile(0.0) + c_goal
    w = 0.0
    lift = 0.0
    ref = [asl, 0.0, 0.0]
    mode = "hold"
    datum = profile(0.0)
    relay: list[tuple[float, float]] = []
    relay_t = -1e9
    history: list[tuple[float, float]] = []
    f_eff = min(FLOOR, c_goal)
    out = {"min_agl": 1e9, "max_agl": -1e9, "under_band_s": 0.0, "under_floor_s": 0.0,
           "max_need": 0.0, "min_kmh": 1e9, "switches": 0.0, "max_w": 0.0, "max_gap": 0.0,
           "bind_s": 0.0, "min_wait": 1.0}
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
            relay = [(s_old + k * step_m, profile(s_old + k * step_m))
                     for k in range(1, int(reach_m / step_m) + 1)] if look else []
        g0 = profile(s)
        pts = [(sa - s, tt) for sa, tt in relay if sa - s > 0.0]
        lead = LEAD_S * eng_factor
        v_rise = RISE_SHARE * V_HI
        e0 = ground_line(pts, g0, v, 0.0, v_rise, lead)
        e1 = ground_line(pts, g0, v, ahead_s, v_rise, lead)
        e_near = ground_line(pts, g0, v, min(ahead_s, 1.0), v_rise, lead)
        band = BAND * c_goal
        # D9-3: the 10 % rule on the ground line.
        # The ground may come up under a held height only as far as leaves the
        # floor its own tolerance: 2.5 m at 'altitude 50', 10 m at 'altitude 100'.
        band_up = min(band, max(c_goal - f_eff * (1.0 - DIP), 0.0)) if low_band else band
        if mode == "hold" and (e0 - datum > band_up or datum - e0 > band):
            mode = "follow"
            out["switches"] += 1
        goal_rate = 0.0
        if mode == "follow":
            datum = e0
            if ahead:
                goal_rate = clamp((e1 - e0) / ahead_s, V_LO, V_HI)
                if goal_rate < 0.0:
                    # A fall is followed, never led: no descent before the crest.
                    goal_rate = clamp(min((e_near - e0) / min(ahead_s, 1.0), 0.0), V_LO, 0.0)
        goal = datum + c_goal
        e = goal - ref[0]
        if mode == "follow" and abs(e) <= RELEASE * band and abs(ref[1]) <= SETTLE \
                and abs(goal_rate) <= SETTLE and abs(e1 - e0) <= RELEASE * band:
            mode = "hold"
            out["switches"] += 1
        # D9-4: the plan in sea-level height; the rates sum inside the limits.
        a_max = a_max_height(v * 3.6)
        # D9-7: the clock of 1.16, and one more line: a plan whose own rate
        # points away from its goal does not wait (`clock_goal`). Without it a
        # plan stopped while sinking, under an aircraft the floor's need holds
        # up, keeps its sign and never runs again.
        way = ref[1] if ref[1] != 0.0 else e
        gap = (ref[0] - asl) * (1.0 if way >= 0.0 else -1.0)
        wait = wait_factor(gap, LEAD_H)
        if clock_goal and way * e < 0.0:
            wait = 1.0
        row_hi = max(V_HI - max(goal_rate, 0.0), 0.0)
        row_lo = min(V_LO - min(goal_rate, 0.0), 0.0)
        ref = advance(ref, e, goal_rate, row_lo, row_hi, a_max, J_H, DT, wait)
        a_u = ref[2] * wait + K_VS * (ref[1] - w) + K_ALT * (ref[0] - asl)
        a_u = clamp(a_u, -A_DOWN, A_UP)
        # D9-5: the floor now and the floor line ahead, one need.
        h = asl - g0
        lag = NEED_LAG_S * eng_factor
        a_need = max(floor_need(h, w, f_eff * (1.0 - DIP)),
                     need_ahead(pts, g0, asl, w, v, f_eff, lag))
        a_lo = floor_bound(a_need)
        if a_lo > a_u:
            a_u = a_lo
            out["bind_s"] += DT
        # D9-6: the speed the ground allows.
        v_flown = v_goal
        if give and answered:
            # D9-6 as answered (U90, U91): one lower bound, 100 km/h, for both
            # lines; a speed goal at or under 100 km/h is not slowed.
            sa = speed_allowed(pts, asl, v, f_eff * (1.0 - RELIEF), lag)
            if give_goal:
                sa = min(sa, speed_allowed(pts, asl, v, c_goal * (1.0 - BAND), lag))
            v_flown = min(v_goal, max(sa, GIVE_FLOOR_ANSWERED))
        elif give:
            # D9-6 as first written (superseded 2026-12-07, U90, U91).
            # For the floor line: as slow as lift needs, never under 100 km/h.
            v_flown = min(v_goal, max(speed_allowed(pts, asl, v, f_eff * (1.0 - RELIEF), lag),
                                      GIVE_FLOOR if not cap50 else v_goal - GIVE_MAX, GIVE_FLOOR))
            if give_goal:
                # For the set height: the same function, by 50 km/h at most.
                v_flown = min(v_flown, max(speed_allowed(pts, asl, v, c_goal * (1.0 - BAND), lag),
                                           v_goal - GIVE_MAX, GIVE_FLOOR))
        a_f = clamp((v_flown - v) / 2.0, -SPEED_ACC, SPEED_ACC)
        # The aircraft: lift at the collective's pace, a top by speed, energy.
        top = LOSS * (climb_top(v) + v * max(-a_f, 0.0) / G)
        lift_cmd = clamp(a_u + LOSS * w, -LOSS * 12.0, top)
        rate = LIFT_JERK / eng_factor if lift_cmd > lift else LIFT_JERK
        lift += clamp(lift_cmd - lift, -rate * DT, rate * DT)
        w += (lift - LOSS * w) * DT
        asl += w * DT
        v += a_f * DT
        s += v * DT
        t += DT
        h = asl - profile(s)
        out["min_agl"] = min(out["min_agl"], h)
        out["max_agl"] = max(out["max_agl"], h)
        if h < c_goal * (1.0 - BAND):
            out["under_band_s"] += DT
        if h < f_eff * (1.0 - DIP):
            out["under_floor_s"] += DT
        out["max_need"] = max(out["max_need"], a_need)
        out["min_kmh"] = min(out["min_kmh"], v * 3.6)
        out["max_w"] = max(out["max_w"], w)
        out["max_gap"] = max(out["max_gap"], gap)
        out["min_wait"] = min(out["min_wait"], wait)
    return out


def piecewise(knots: list[tuple[float, float]]) -> Callable[[float], float]:
    def f(s: float) -> float:
        if s <= knots[0][0]:
            return knots[0][1]
        for (s0, h0), (s1, h1) in zip(knots, knots[1:]):
            if s <= s1:
                return h0 + (h1 - h0) * (s - s0) / (s1 - s0)
        return knots[-1][1]
    return f


def show(name: str, r: dict[str, float]) -> None:
    print(f"{name:58s} AGL {r['min_agl']:6.1f}..{r['max_agl']:6.1f}  under10% {r['under_band_s']:5.1f}s"
          f"  underfloor {r['under_floor_s']:5.1f}s  need {r['max_need']:4.2f}  bind {r['bind_s']:5.1f}s"
          f"  min {r['min_kmh']:5.1f} km/h  w {r['max_w']:4.1f}  wait {r['min_wait']:4.2f}  sw {r['switches']:.0f}")


def toy() -> None:
    rise30 = piecewise([(0, 0), (3000, 0), (3300, 30), (6000, 30)])
    roll = lambda s: 4.0 * math.sin(2.0 * math.pi * s / 800.0)  # noqa: E731
    ridge60 = piecewise([(0, 0), (3000, 0), (3400, 60), (3800, 0), (6000, 0)])
    ridge150 = piecewise([(0, 0), (3000, 0), (3800, 150), (4600, 0), (7000, 0)])
    cliff = piecewise([(0, 80), (3000, 80), (3050, 0), (6000, 0)])
    flank15 = piecewise([(0, 0), (2000, 0), (8000, 900), (11000, 900)])
    flank25 = piecewise([(0, 0), (2000, 0), (6000, 1000), (9000, 1000)])
    print("-- the 30 m rise of sortie 14 (flown: 72 m at 'altitude 100')")
    show("30 m rise, 'altitude 100', 200 km/h, no grid", run(rise30, 6000, 200, 100, look=False))
    show("30 m rise, ground line, rate not read ahead", run(rise30, 6000, 200, 100, ahead=False))
    for a in (1.0, 2.0, 4.0):
        show(f"30 m rise, ground line, rate read {a:.0f} s ahead", run(rise30, 6000, 200, 100, ahead_s=a))
    print("-- the 10 % rule")
    show("rolling +-4 m, 'altitude 50', 200 km/h", run(roll, 8000, 200, 50))
    show("rolling +-4 m, 'altitude 50', hold band kept off the floor line", run(roll, 8000, 200, 50, low_band=True))
    show("rolling +-4 m, 'altitude 100', 200 km/h", run(roll, 8000, 200, 100))
    show("80 m cliff down, 'altitude 100', 200 km/h", run(cliff, 6000, 200, 100))
    print("-- ridges")
    show("60 m ridge, 'altitude 50', 250 km/h, no grid (the law today)", run(ridge60, 6000, 250, 50, look=False))
    for c in (50, 100):
        for kmh in (150, 200, 250):
            show(f"60 m ridge (15 %), 'altitude {c}', {kmh} km/h", run(ridge60, 6000, kmh, c))
            show(f"150 m ridge (19 %), 'altitude {c}', {kmh} km/h", run(ridge150, 7000, kmh, c))
    show("60 m ridge, 'altitude 50', 250 km/h, engines spooled (x2)", run(ridge60, 6000, 250, 50, eng_factor=2.0))
    show("150 m ridge, 'altitude 50', 250 km/h, engines spooled (x2)", run(ridge150, 7000, 250, 50, eng_factor=2.0))
    show("150 m ridge, 'altitude 50', 250 km/h, no speed give", run(ridge150, 7000, 250, 50, give=False))
    show("150 m ridge, 'altitude 50', 250 km/h, 2 km reach", run(ridge150, 7000, 250, 50, reach_m=2000))
    show("150 m ridge, 'altitude 100', 250 km/h, floor give only", run(ridge150, 7000, 250, 100, give_goal=False))
    print("-- flanks: what the speed gives")
    for name, prof, length in (("15 % flank", flank15, 11000), ("25 % flank", flank25, 9000)):
        for c in (50, 100):
            for kmh in (150, 200, 250):
                show(f"{name}, 'altitude {c}', {kmh} km/h", run(prof, length, kmh, c))
            show(f"{name}, 'altitude {c}', 250 km/h, floor give only", run(prof, length, 250, c, give_goal=False))
            show(f"{name}, 'altitude {c}', 250 km/h, floor give capped 50 km/h (superseded)",
                 run(prof, length, 250, c, give_goal=False, cap50=True, answered=False))
            show(f"{name}, 'altitude {c}', 250 km/h, D9-6 as first written (superseded)",
                 run(prof, length, 250, c, answered=False))
            show(f"{name}, 'altitude {c}', 250 km/h, no speed give", run(prof, length, 250, c, give=False))


def store(db: str, src: str, headings: list[float]) -> None:
    sys.path.insert(0, src)
    import sqlite3

    from coordinates import wgs84_to_dcs  # type: ignore[import-not-found]
    from store.reader import sample_grid  # type: ignore[import-not-found]

    conn = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    lat = 35.0 + 2.0 / 60.0 + 38.0 / 3600.0
    lon = 32.0 + 24.0 / 60.0 + 30.0 / 3600.0
    x0, z0 = wgs84_to_dcs("Syria", lat, lon)
    for hdg in headings:
        r = math.radians(hdg)
        knots = []
        for d in range(0, 26001, 250):
            h = sample_grid(conn, "elevation", x0 + d * math.cos(r), z0 + d * math.sin(r))
            knots.append((float(d), max(float(h or 0.0), 0.0)))
        prof = piecewise(knots)
        steep = max((b[1] - a[1]) / (b[0] - a[0]) for a, b in zip(knots[::2], knots[2::2]))
        print(f"-- heading {hdg:.0f}: highest {max(k[1] for k in knots):.0f} m, steepest 500 m {steep * 100:.0f} %")
        for c in (100.0, 50.0):
            for kmh in (150, 200, 250):
                show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', {kmh} km/h", run(prof, 26000, kmh, c))
            show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', 250 km/h, no speed give", run(prof, 26000, 250, c, give=False))
            show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', 200 km/h, no grid", run(prof, 26000, 200, c, look=False))
            show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', 150 km/h, clock as 1.16", run(prof, 26000, 150, c, clock_goal=False))
            show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', 200 km/h, hold band kept off the floor line",
                 run(prof, 26000, 200, c, low_band=True))
            show(f"hdg {hdg:.0f}, 'altitude {c:.0f}', 250 km/h, 2 km reach", run(prof, 26000, 250, c, reach_m=2000))


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "store":
        store(sys.argv[2], sys.argv[3], [float(a) for a in sys.argv[4:]] or [105.0])
    else:
        toy()
