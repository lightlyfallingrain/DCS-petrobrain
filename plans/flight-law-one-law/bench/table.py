"""BL-B154 Stage 1, bench only (DCS World video game add-on; toy plant, sanity only).

Runs `remedies_grid.lua` for a list of settings and prints one comparison table: the source of
the table in `plans/flight-law-one-law/bench-stage1-remedies.md`. Run from the repo root:

    python3 plans/flight-law-one-law/bench/table.py

Each column is `stick_rate_max (/s) / w_pitch / k_rate (/s)`. Cells: (o1), (o2) the nose's range
in degrees and the nose rate's swing over the last 5 s in deg/s; (o4) the smallest control left
and the nose's range in degrees; (o5), (o1m) the nose rate's swing over the last 5 s in deg/s;
(u) the largest bank in degrees. `HB@t` is a hand-back at t seconds; `*` marks a case that does
not pass.
"""

from __future__ import annotations

import shutil
import subprocess
import sys
from pathlib import Path

GRID = Path(__file__).with_name("remedies_grid.lua")

#: (stick_rate_max, w_pitch, k_rate)
SETTINGS: tuple[tuple[str, str, str], ...] = (
    ("1.5", "1.0", "4"),
    ("2.0", "1.0", "4"),
    ("1.5", "0.6", "4"),
    ("2.0", "0.6", "4"),
    ("2.0", "0.9", "4"),
    ("1.5", "1.0", "3"),
    ("1.5", "1.0", "2.5"),
    ("2.0", "1.0", "2.5"),
    ("1.5", "1.0", "2"),
)


def main() -> int:
    exe = shutil.which("luajit") or shutil.which("lua5.1") or shutil.which("lua")
    if exe is None:
        print("no Lua interpreter on PATH", file=sys.stderr)
        return 1
    cases: list[str] = []
    cells: dict[tuple[tuple[str, str, str], str], str] = {}
    for setting in SETTINGS:
        rate, weight, k_rate = setting
        out = subprocess.run(
            [exe, str(GRID), rate, weight, f"k_rate={k_rate}"],
            capture_output=True,
            text=True,
            check=True,
        ).stdout
        for line in out.splitlines():
            parts = line.split("\t")
            case, verdict = parts[2], parts[3]
            kv = dict(item.split("=", 1) for item in parts[4:])
            if case not in cases:
                cases.append(case)
            if kv["hb"] != "nil":
                cell = "HB@" + kv["hb"].split("@")[1]
            elif case.startswith("o4"):
                cell = f"{kv['left']} {kv['nose']}"
            elif case.startswith("u "):
                cell = kv["bank"]
            elif case.startswith(("o1 ", "o2")):
                low, high = kv["nose"].split("..")
                cell = f"{float(high) - float(low):.1f}d {kv['late']}"
            else:
                cell = kv["late"]
            cells[(setting, case)] = cell + ("" if verdict == "pass" else "*")
    print("case".ljust(28) + " ".join("/".join(s).rjust(16) for s in SETTINGS))
    for case in cases:
        print(case.ljust(28) + " ".join(cells[(s, case)].rjust(16) for s in SETTINGS))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
