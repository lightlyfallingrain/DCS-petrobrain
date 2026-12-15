"""How long does a live ball reading stand still? Runs of bit-identical ball values while the one law flies."""
import glob
import os
import json
from collections import Counter

R = os.environ.get("ACCEPTANCE_DIR", "docs/acceptance") + "/"  # the flight logs live in the repo root only
files = sorted(glob.glob(R + "logs-2026-12-0[567]/b154-card*/**/trace*.jsonl", recursive=True))
for f in files:
    card = [p for p in f.split("/") if p.startswith("b154-card")][0]
    runs = []
    prev = None
    t0 = None
    tl = None
    quiet = True
    tot = 0.0
    ctl_same = True
    pc = None
    for line in open(f):
        try:
            d = json.loads(line)
        except Exception:
            continue
        if d.get("law") != "one" or d.get("ball") is None:
            if prev is not None and tl - t0 > 0:
                runs.append((tl - t0, t0, prev, ctl_same))
            prev = None
            continue
        b = d["ball"]
        c = (d.get("a1100"), d.get("a1101"), d.get("a1102"), d.get("a1103"))
        if b != prev:
            if prev is not None:
                runs.append((tl - t0, t0, prev, ctl_same))
            prev = b
            t0 = d["t"]
            ctl_same = True
            pc = c
        else:
            if c != pc:
                ctl_same = False
        tl = d["t"]
        tot += 0.038
    n = len(runs)
    h = Counter()
    for r in runs:
        for th in (0.1, 0.2, 0.3, 0.5, 1.0, 2.0):
            if r[0] >= th:
                h[th] += 1
    long = sorted([r for r in runs if r[0] >= 0.3], reverse=True)[:12]
    print(card, "one-law s %.0f" % tot, "runs", n, dict(sorted(h.items())))
    for r in long:
        print("    %.2f s at t %.1f ball %.4f controls_still=%s" % r)
