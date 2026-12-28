# WM-M14 review — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role / workflow:** self-review (non-agentic workflow); not an independent review or DoD.
- **Revision:** `9631b811` (code); plan and this file are the only later changes.
- **Verdict:** ready to integrate, pending the user's call on F1–F2 and on integrating without
  independent review.

## Evidence

- world-model full suite: 699 passed, 3 skipped; ruff, format, mypy clean.
- aircraft-layer full suite: 2441 passed, 1 failed; the failure
  (`test_flight_control_one_law_gate.py`, frame-loop row 689 float drift) fails identically on clean
  `main` (F4). New tests incl. the stubbed LuaJIT Hook run pass; ruff, format, mypy clean.
- body-layer full suite: 5218 passed, 4 xfailed.
- Settlement pass on 52,000 synthetic buildings (a 10 km city + 200 villages): 0.3 s; completeness
  check ≈ 0.1 s per 10,000 leaf lookups. One pass at most every 30 s, in the gatherer process.
- Security: `/dcs_files` serves one fixed name, theatre `[A-Za-z0-9_]{1,64}`, resolved path must stay
  under `Mods/terrains` (symlink escape tested), 4 MiB cap, read-only. Lua splice is five validated
  `%d`; type names and theatre stripped to `[%w_]`. Bodies capped (1 KiB request, 500 objects).

## Findings

- **F1 (open, user): absent settlements read as no settlement.** Like WM-M13's F1: until a cell is
  searched, "nearest settlement" can name a farther one ("near X, 3 km") where an unsearched village
  is closer. Provisional outlines (D2) shrink the window; it remains at the swath edge.
- **F2 (open, user): gathered outlines now occlude sightlines.** body-layer's settlement occlusion
  reads any `settlement` polygon; with OSM stores moved aside (WM-M13 D1) it had none, so detection
  through villages changes once outlines exist. Same mechanism and margin class as the OSM outlines
  it had before.
- **F3 (unflown):** scenery call cost (≈ 6 ms at the 500 cap, from P1's ≈ 11 µs per object kept),
  whether DCS's sphere tests object points or bounding boxes, `wslpath` in the Windows run script,
  and building words on theatres other than Syria. The trace measures all on the first flight.
- **F4 (pre-existing, not this branch):** the one-law gate fixture test fails on `main`.
