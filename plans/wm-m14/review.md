# WM-M14 review — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role / workflow:** self-review (non-agentic workflow); not an independent review or DoD.
- **Revision:** `d2c63904` (code).
- **Verdict:** ready to integrate, pending the user's call on integrating without independent
  review.

## Evidence

- world-model full suite: 700 passed, 3 skipped; ruff, format, mypy clean.
- aircraft-layer full suite: 2442 passed, 1 failed; the failure
  (`test_flight_control_one_law_gate.py`, frame-loop row 689 float drift) fails identically on clean
  `main` (F4). New tests incl. the stubbed LuaJIT Hook run pass; ruff, format, mypy clean.
- body-layer full suite: 5218 passed, 4 xfailed.
- Settlement pass on 52,000 synthetic buildings (a 10 km city + 200 villages): 0.3 s; completeness
  check ≈ 0.1 s per 10,000 leaf lookups. One pass at most every 30 s, in the gatherer process.
- Security: `/dcs_files` serves one fixed name, theatre `[A-Za-z0-9_]{1,64}`, resolved path must stay
  under `Mods/terrains` (symlink escape tested), 4 MiB cap, read-only. Lua splice is five validated
  `%d`; type names and theatre stripped to `[%w_]`. Bodies capped (1 KiB request, 500 objects).

## Findings

- **F1 (resolved, D3):** an ungathered village was read as no settlement; `towns.lua` place points
  now answer `nearest_settlement` until an outline exists. A village absent from `towns.lua` stays
  unknown until its cell is searched.
- **F2 (resolved, D4):** outlines no longer make an area check "cannot look"; probe points test
  buildings in DCS instead. Spotting (naked-eye) never used outlines.
- **F3 (unflown):** scenery call cost (≈ 6 ms at the 500 cap, from P1's ≈ 11 µs per object kept),
  whether DCS's sphere tests object points or bounding boxes, `wslpath` in the Windows run script,
  and building words on theatres other than Syria. The trace measures all on the first flight.
  Probe-point building search cost: one `SEGMENT` per point (≤ `MAX_PROBE_POINTS`), measured
  ≈ 10 µs each on unit sightlines.
- **F5 (known limitation, accepted 2026-12-29):** forest hides an area-check target only through
  OSM `landcover` outlines; a DCS-only store has none, so a unit in a wood can read "seen, gone".
  No scripting call sees trees or vegetation areas
  (`aircraft-layer/research/2026-09-29-tree-los-probe-results.md`). Fixed by OSM opt-in (WM-M16);
  a DCS-native source is open in X-B32.
- **F4 (pre-existing, not this branch):** the one-law gate fixture test fails on `main`.
