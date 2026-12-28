# WM-M13 review — self-review

Petrobrain is a single-player DCS World video game add-on; nothing controls real hardware.

- **Role / workflow:** self-review (non-agentic workflow); not an independent review or DoD.
- **Revision:** the `feature/wm-m13` commit that adds this file.
- **Verdict:** ready for the user's integration decision.

## Evidence

- world-model full suite: 668 passed, 3 skipped; ruff, format, mypy clean.
- body-layer full suite: 5218 passed, 4 xfailed (reader seam unchanged).
- `describe_position` checked by hand on a created empty store and a filled one.
- Line agreement and cost: `world-model/research/2026-12-28-wm-m13-gathered-lines.md`.

## Findings (resolved)

- An `OSError` creating the store would have ended the gather loop: caught, traced `no_store`.
- After a restart, cells already final each took a 5 s pass: final cells now cost no pass.

## Risks accepted

- Theatre store written in place while body-layer and the API read it: short transactions, readers
  wait under SQLite's 5 s busy timeout. Not exercised under a live mission.
- A mission on a theatre whose store is missing races body-layer's check only if the gatherer
  starts after the mission (it creates every registered theatre's store at its own start).
- DCS heights (not SRTM) and in-flight behaviour unchecked until a gather flight.
