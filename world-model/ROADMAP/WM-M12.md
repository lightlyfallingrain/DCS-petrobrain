# WM-M12 — Gather elevation and terrain type in flight, end to end — CLOSED

**Closed 2026-12-28.** Stages S1–S5 merged as `a393b569` (`feature/wm-b21`), integrated by user
direction on self-review (non-agentic workflow). Verdict: `plans/wm-m12/review.md`.

- [x] **WM-M12 — elevation and surface type gathered from DCS by snail cell, served by
  `describe_position`.** #status/done · raised 2026-12-28 (user, [[WM-B21]])

  Why: no prebuilt theatre store; data is gathered where the player flies. This is the thin chain
  every later kind rides on.

  Scope: LOS hook `gather` op (one cell per bridge call, raw values, own cadence); collector
  `POST /command/gather` and `GET /gather/latest`; world-model planner (theatre and ownship from the
  collector, snail order, nearest-ahead first, next depth-1 cell ahead near the edge, skips covered
  cells); ingest into the probe store at 100 m with per-cell coverage; `describe_position` answering
  from gathered data. Design: `plans/wm-b21/plan.md`.

  Not blocked by the P1 probe flight (user, 2026-12-28): call size and rate start as provisional
  tuning values; P1 (`docs/acceptance/2026-12-28-wm-b21-gather-probe.md`) retunes them.
