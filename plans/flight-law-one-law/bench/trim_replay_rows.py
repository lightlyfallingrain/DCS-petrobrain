import glob
import os
import json
import pickle

import numpy as np

R = os.environ.get("ACCEPTANCE_DIR", "docs/acceptance") + "/"  # the flight logs live in the repo root only
OUT = "rows.pkl"  # written to the current directory
files = sorted(glob.glob(R + "logs-2026-12-0[67]/b154-card*/**/trace*.jsonl", recursive=True))
rows = []
for f in files:
    parts = f.split("/")
    card = [p for p in parts if p.startswith("b154-card")][0]
    prev = None
    same = 0
    L = []
    for line in open(f):
        try:
            d = json.loads(line)
        except Exception:
            continue
        key = (d.get("ball"), d.get("a1100"), d.get("a1101"), d.get("a1102"), d.get("a1103"))
        same = same + 1 if key == prev else 0
        prev = key
        d["_same"] = same
        L.append(d)
    ts = np.array([d["t"] for d in L])
    for d in L:
        g = d.get
        if None in (g("ball"), g("aoss"), g("m_ias"), g("psidot"), g("bank"), g("v_u"), g("ck_c")):
            continue
        if d["_same"] > 5:
            continue
        j = int(np.searchsorted(ts, d["t"] - 2.0))
        c0 = L[j].get("ck_c")
        if c0 is None:
            continue
        rows.append(
            (card, d["t"], d["m_ias"] * 3.6, d["aoss"], d["ball"], d["psidot"], d["bank"], d["v_u"],
             d["ck_c"], abs(d["ck_c"] - c0), str(d.get("mode")), str(d.get("law")), g("m_agl"))
        )
pickle.dump(rows, open(OUT, "wb"))
print(len(files), len(rows))
a = np.array([r[2:10] for r in rows], float)
for k, n in enumerate(["ias", "aoss", "ball", "psidot", "bank", "v_u", "ck_c", "dc"]):
    print(n, np.percentile(a[:, k], [1, 25, 50, 75, 99]).round(3))
print(set(r[10] for r in rows), set(r[11] for r in rows))
for f in files:
    print(f)
