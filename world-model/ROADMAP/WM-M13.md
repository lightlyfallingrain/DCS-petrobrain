# WM-M13 — Ridges and valleys from gathered heights — CLOSED

**Closed 2026-12-28.** Merged from `feature/wm-m13`, integrated by user direction on self-review
(non-agentic workflow). Verdict: `plans/wm-m13/review.md`.

- [x] **WM-M13 — ridge/valley lines processed from heights gathered in flight.** #status/done ·
  raised 2026-12-28 (user, [[WM-B21]])

  Why: Petrovich's "beyond the ridge" and "in a valley" wording must work without SRTM.

  Scope: existing geomorphons pipeline over gathered heights, per 11.1 km snail cell once it and 2 km
  around are gathered; lines judged whole over 5 km more, then cut to the cell; lines that may continue
  into ungathered terrain provisional and replaced as gathering fills in. The gatherer creates the
  theatre store when missing (user, 2026-12-28). Evidence:
  `world-model/research/2026-12-28-wm-b21-ridge-window-check.md`,
  `world-model/research/2026-12-28-wm-m13-gathered-lines.md`. Design: `plans/wm-m13/plan.md`.

  Depends on: [[WM-M12]].

  Known limitation (user, 2026-12-28): callers cannot tell an unprocessed cell from terrain without
  lines, so "beyond the ridge" can be said with a second ridge in an unprocessed cell. DCS heights
  unchecked until a gather flight.
