"""BL-B154 amendment 12a (plan 1.22 (8) to (13)): the ground's speed bound at 135 km/h.

DCS World video game add-on. A plan-level bench, not the law and not the toy
plant. It re-runs `ground_perf.py`'s amendment 10 aircraft (D10-1, D10-2, D10-3)
with D9-6's lower bound at 100 km/h (U90, U91 as answered 2026-12-07) and at
135 km/h (`one_law.best_climb_kmh`, the user's decision of 2026-12-08), on the
recorded ground of card 8b row 10 and on toy flanks of 15 % to 35 %.

The bench's aircraft climbs 10 m/s at 200 km/h and below, at every speed down
to 100 km/h. Card 9c measured 12.3 m/s at its peak at 140 km/h and three
break-offs at 100 km/h, so the 100 km/h rows are a climb the real aircraft
does not hold. Read the differences between the two bounds, not the sizes.

It does not model D12-10 (the speed floor from the ground for a commanded
speed under 135 km/h) or D12-11 (the performance end of the climb by speed):
both act under 135 km/h, where this bench has no speed-dependent climb.

Usage:  python3 floor_135.py
"""

from __future__ import annotations

import ground_line as gl
import ground_perf as gp

AMENDMENT_10 = dict(top_need=True, slow_need=True, shed=False)


def main() -> None:
    p8b = gl.piecewise([(float(a), b) for a, b in gp.CARD8B])
    grounds = (
        ("150 m ridge", gl.piecewise([(0, 0), (3000, 0), (3800, 150), (4600, 0), (7000, 0)]), 7000),
        ("15 % flank", gl.piecewise([(0, 0), (2000, 0), (8000, 900), (11000, 900)]), 11000),
        ("25 % flank", gl.piecewise([(0, 0), (2000, 0), (6000, 1000), (9000, 1000)]), 9000),
        ("30 % flank", gl.piecewise([(0, 0), (2000, 0), (5000, 900), (8000, 900)]), 8000),
        ("35 % flank", gl.piecewise([(0, 0), (2000, 0), (5000, 1050), (8000, 1050)]), 8000),
    )
    for floor_kmh in (100.0, 135.0):
        gl.GIVE_FLOOR_ANSWERED = floor_kmh / 3.6
        print(f"-- D9-6's lower bound {floor_kmh:.0f} km/h")
        gp.show("card 8b row 10, 'altitude 60', 250 km/h", gp.run(p8b, 4600, 250, 60, asl0=522.6, w0=-2.7, **AMENDMENT_10))
        for name, prof, length in grounds:
            for kmh in (150, 200, 250):
                gp.show(f"{name}, 'altitude 50', {kmh} km/h", gp.run(prof, length, kmh, 50, **AMENDMENT_10))


if __name__ == "__main__":
    main()
