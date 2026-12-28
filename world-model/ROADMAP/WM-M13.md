# WM-M13 — Ridges and valleys from gathered heights

- [~] **WM-M13 — ridge/valley lines processed from heights gathered in flight.** #status/in-progress ·
  raised 2026-12-28 (user, [[WM-B21]])

  Why: Petrovich's "beyond the ridge" and "in a valley" wording must work without SRTM.

  Scope: existing geomorphons pipeline over gathered heights, per 11.1 km snail cell once it and 2 km
  around are gathered; lines judged whole over 5 km more, then cut to the cell; lines that may continue
  into ungathered terrain provisional and replaced as gathering fills in. The gatherer creates the
  theatre store when missing (user, 2026-12-28). Evidence:
  `world-model/research/2026-12-28-wm-b21-ridge-window-check.md`,
  `world-model/research/2026-12-28-wm-m13-gathered-lines.md`. Design: `plans/wm-m13/plan.md`.

  Depends on: [[WM-M12]].

  Next action: integrate `feature/wm-m13` (self-reviewed); DCS heights unchecked until a gather flight.
