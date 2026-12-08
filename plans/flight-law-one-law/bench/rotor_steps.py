"""BL-B154 amendment 12 (plan 1.22): the 100 km/h break-offs of card 9c, the
pedal line and the stepped rotor hold.

DCS World video game add-on. A plan-level bench, not the law and not the toy
plant. It reads a recorded trace (card 9c by default) and prints:

  1. per climb: seconds with the collective at its top, the lowest rotor RPM,
     the largest pedal written, seconds with the pedal at 0.90 or more, and
     how much collective each binding line took back (`ol_lim` at each step
     the collective came down)
  2. per break-off at 100 km/h: when the pedal reached its stop, when the
     nose left its heading by 5 deg, when the control-left line first asked
     the collective down, and when the pedal line of D12-1 would have
     (clamp(K_PED * (pedal left - PED_ZERO), -pace, +pace), open loop: it
     shows when the line would have spoken, not what the aircraft would then
     have done)
  3. the rotor's answer to a lowering: seconds from the first lowering to the
     RPM no longer falling and to it rising, and the collective taken by then
  4. a first-order stand-in for the rotor (its three numbers read off the
     trace, see RPM_TOP below), and the stepped hold of D12-2 to D12-5 flown
     on it for four sags (closed loop on the stand-in only).
     The stand-in knows nothing of speed, vertical speed or the engines'
     state; read the order of events and the step counts, not the sizes.

Collective here is the law's own sense, +1.0 the top (`-out_collective`).

Usage:  python3 rotor_steps.py [trace.jsonl]
"""

from __future__ import annotations

import json
import sys

DEFAULT = "/Users/sg/Code/DCS-petrobrain/docs/acceptance/logs-2026-12-08/b154-card9c/trace.jsonl"

C_PACE = 0.4  # /s, existing
K_PED = 4.0  # /s per unit of pedal left, D12-1 first cut
PED_ZERO = 0.10  # pedal left at which the raise stops, D12-1 first cut
STEP = 0.4  # 20 % of the collective's travel of 2.0 (the user)
RPM_ZERO = 88.0  # existing rpm_zero_pct: the trigger
RPM_CLEAR = 89.0  # recovered: 1 % above the trigger
STILL = 0.1  # %/s: under -STILL is falling, over +STILL is rising
T_RPM = 1.0  # s, existing look-ahead
GIVE = 0.04  # /s, the give-back pace far below the mark
GIVE_NEAR = 0.25  # share of GIVE at and beyond the mark
K_GIVE = 0.4  # /s per %, the existing k_rpm on the give-back

CLIMBS = ((135.0, 252.0), (380.0, 452.0), (583.0, 658.0), (782.0, 881.0))
CYCLES = ((150.0, 182.0), (184.0, 203.0), (205.0, 225.0))


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def load(path: str) -> list[dict]:
    rows = []
    with open(path) as fh:
        for line in fh:
            r = json.loads(line)
            if r.get("out_collective") is not None and r.get("rpm") is not None:
                rows.append(r)
    return rows


def window(rows: list[dict], a: float, b: float) -> list[dict]:
    return [r for r in rows if a <= r["t"] <= b]


def climbs(rows: list[dict]) -> None:
    print("1. per climb")
    for a, b in CLIMBS:
        r = window(rows, a, b)
        if not r:
            continue
        dt = (r[-1]["t"] - r[0]["t"]) / len(r)
        took: dict[str, float] = {}
        for p, q in zip(r, r[1:]):
            d = q["out_collective"] - p["out_collective"]
            if d > 0.0:
                took[str(p.get("ol_lim"))] = took.get(str(p.get("ol_lim")), 0.0) + d
        ias = sum(x["m_ias"] for x in r) / len(r) * 3.6
        print(
            f"  t {a:.0f}-{b:.0f} s  {ias:3.0f} km/h  at top {sum(1 for x in r if x['out_collective'] <= -0.99) * dt:5.1f} s"
            f"  rotor min {min(x['rpm'] for x in r):.1f} %  pedal max {max(x['out_pedals'] for x in r):.2f}"
            f"  pedal>=0.90 {sum(1 for x in r if x['out_pedals'] >= 0.90) * dt:5.1f} s"
            f"  sideslip max {max(abs(x['aoss']) for x in r):.0f} deg"
            f"  taken back by line (travel 2.0): { {k: round(v, 2) for k, v in sorted(took.items())} }"
        )


def first(r: list[dict], pred) -> float | None:
    for x in r:
        if pred(x):
            return x["t"]
    return None


def cycles(rows: list[dict]) -> None:
    print("2. per break-off at 100 km/h (times in s; '-' never)")
    for a, b in CYCLES:
        r = window(rows, a, b)
        f = lambda v: "-" if v is None else f"{v:.1f}"
        t_ped90 = first(r, lambda x: x["out_pedals"] >= 0.90)
        t_stop = first(r, lambda x: x["out_pedals"] >= 0.995)
        t_line = first(r, lambda x: clamp(K_PED * ((1.0 - x["out_pedals"]) - PED_ZERO), -C_PACE, C_PACE) < 0.0)
        t_nose = first(r, lambda x: abs((x["psi"] + 180.0) % 360.0 - 180.0) > 5.0 and x["t"] > (t_ped90 or a))
        t_left = first(r, lambda x: (x.get("ol_line_left") or 0.0) < 0.0)
        t_rpm = first(r, lambda x: (x.get("ol_line_rpm") or 0.0) < 0.0)
        print(
            f"  t {a:.0f}-{b:.0f}: pedal 0.90 at {f(t_ped90)}, pedal line asks down from {f(t_line)}, pedal on its stop {f(t_stop)},"
            f" nose 5 deg off {f(t_nose)}, rotor line asks down {f(t_rpm)}, control-left line asks down {f(t_left)};"
            f" nose off at most {max(abs((x['psi'] + 180.0) % 360.0 - 180.0) for x in r):.0f} deg,"
            f" sideslip {max(abs(x['aoss']) for x in r):.0f} deg, bank {max(abs(x['bank']) for x in r):.0f} deg,"
            f" lowest collective {min(-x['out_collective'] for x in r):+.2f}, sink {-min(x['v_u'] for x in r):.1f} m/s"
        )


def answers(rows: list[dict]) -> None:
    print("3. the rotor's answer to a lowering from the top")
    r = window(rows, 150.0, 232.0)
    i = 0
    while i < len(r) - 1:
        if r[i]["out_collective"] <= -0.995 and r[i + 1]["out_collective"] > -0.995:
            t0, c0 = r[i]["t"], -r[i]["out_collective"]
            j = i
            while j < len(r) - 1 and -r[j + 1]["out_collective"] <= -r[j]["out_collective"] + 1e-9 and r[j]["t"] - t0 < 8.0:
                j += 1
            seg = r[i : j + 1]
            if c0 - (-seg[-1]["out_collective"]) > 0.1:
                t_still = first(seg, lambda x: x["rpm_rate"] >= -STILL and x["t"] > t0)
                t_rise = first(seg, lambda x: x["rpm_rate"] > STILL)
                c_at = lambda t: next((-x["out_collective"] for x in seg if x["t"] >= t), float("nan")) if t else float("nan")
                print(
                    f"  lowering from t {t0:.1f} s (rotor {r[i]['rpm']:.2f} %, rate {r[i]['rpm_rate']:+.2f} %/s):"
                    f" not falling after {(t_still or float('nan')) - t0:.1f} s (taken {c0 - c_at(t_still):.2f}),"
                    f" rising after {(t_rise or float('nan')) - t0:.1f} s (taken {c0 - c_at(t_rise):.2f});"
                    f" taken in all {c0 + seg[-1]['out_collective']:.2f} in {seg[-1]['t'] - t0:.1f} s"
                )
            i = j + 1
        else:
            i += 1
    quiet = [abs(x["rpm_rate"]) for x in window(rows, 601.0, 638.0)]
    quiet.sort()
    print(f"  rotor rate in a steady climb at the top (t 601-638 s, 200 km/h): 99th percentile {quiet[int(0.99 * len(quiet))]:.2f} %/s")


# The stand-in rotor: with the collective at its top it holds RPM_TOP, each 1.0
# of collective taken back is worth RPM_PER_C until the governed RPM_GOV, and
# it follows with TAU. From the trace: 88.4 to 89.6 % steady at the top (all
# four climbs), 95 to 96 % governed with the collective near +0.4, rising
# 1.6 s after a lowering began (section 3).
RPM_TOP = 89.0
RPM_PER_C = 13.0
RPM_GOV = 96.0
TAU = 2.0


def rotor_eq(c: float, sag: float) -> float:
    return min(RPM_GOV, RPM_TOP + RPM_PER_C * (1.0 - c)) - sag


def hold(sag: float, c_ask: float = 1.0) -> None:
    """The stepped hold on the stand-in. From t 2 s the rotor the engines can
    hold is `sag` % lower at every collective, as a weaker engine state or a
    lower speed would make it."""
    dt = 0.04
    c, rpm = c_ask, rotor_eq(c_ask, 0.0)
    sag_now = 0.0
    cap = None  # the hold's ceiling
    mark = None  # the collective that made the rotor sag
    arrived = None  # time the collective reached the cap
    checks = 0
    steps = 0
    log = []
    hist = [rpm] * 11
    t = 0.0
    low_c, low_rpm = c, rpm
    while t < 60.0:
        if t >= 2.0:
            sag_now = sag
        rate = (hist[-1] - hist[0]) / (10 * dt)
        ahead = rpm + T_RPM * rate
        if cap is None:
            if ahead < RPM_ZERO:
                mark, cap, steps, arrived, checks = c, max(-1.0, c - STEP), 1, None, 0
                log.append(f"t {t:4.1f} step 1: rotor {rpm:.1f} %, cap {cap:+.2f}")
        else:
            if arrived is None:
                if c <= cap + 1e-6:
                    arrived = t
            elif checks < 3:
                due = arrived + checks + 1
                if t >= due:
                    ok = rate >= -STILL if checks < 2 else (rate > STILL or rpm >= RPM_CLEAR)
                    if ok:
                        checks += 1
                    elif cap <= -1.0:
                        checks, arrived = 0, t  # at the travel stop: nothing left to take
                    else:
                        n_check = checks + 1
                        cap, steps, arrived, checks = max(-1.0, cap - STEP), steps + 1, None, 0
                        log.append(f"t {t:4.1f} check {n_check} failed (rotor {rpm:.1f} %, rate {rate:+.2f} %/s), step {steps}: cap {cap:+.2f}")
            else:
                if ahead < RPM_ZERO and rate < -STILL:
                    mark = min(mark, c)
                    cap, steps, arrived, checks = max(-1.0, c - STEP), steps + 1, None, 0
                    log.append(f"t {t:4.1f} sag again while giving back, step {steps}: cap {cap:+.2f}")
                else:
                    near = clamp((mark - cap) / STEP, GIVE_NEAR, 1.0)
                    cap = min(1.0, cap + clamp(K_GIVE * (ahead - RPM_CLEAR), 0.0, GIVE * near) * dt)
        target = c_ask if cap is None else min(c_ask, cap)
        c += clamp(target - c, -C_PACE * dt, C_PACE * dt)
        rpm += (rotor_eq(c, sag_now) - rpm) / TAU * dt
        hist = hist[1:] + [rpm]
        low_c, low_rpm = min(low_c, c), min(low_rpm, rpm)
        t += dt
    print(
        f"  the engines hold {sag:.0f} % less: {steps} step(s), lowest collective {low_c:+.2f}, lowest rotor {low_rpm:.1f} %,"
        f" after 60 s collective {c:+.2f} at rotor {rpm:.1f} % (the collective that holds {RPM_CLEAR:.0f} %: {1.0 - (RPM_CLEAR + sag - RPM_TOP) / RPM_PER_C:+.2f})"
    )
    for line in log:
        print("     " + line)


def main() -> None:
    rows = load(sys.argv[1] if len(sys.argv) > 1 else DEFAULT)
    climbs(rows)
    cycles(rows)
    answers(rows)
    print(f"4. the stepped hold on a stand-in rotor ({RPM_TOP:.0f} % at the top, {RPM_PER_C:.0f} % per 1.0 of collective, {TAU:.0f} s)")
    for sag in (0.5, 2.0, 4.0, 6.0):
        hold(sag)


if __name__ == "__main__":
    main()
