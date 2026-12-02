# BL-W38 — Rejected: persistent omniscient mission-memory store

- [x] **Persistent omniscient mission-memory store, upstream of perception filtering — REJECTED
  2026-09-10.** A performance angle (avoid DCS LOS queries via a coarse world-model precheck) rested
  on a false premise: `line_of_sight_clear` already samples world-model's *local* elevation grid, not
  a live DCS call. Do not revive without a new concrete trigger. `plans/omniscient-mission-memory/plan.md`
  (never merged) has the proposed pipeline for the record. #status/done

## Cleanup 2026-12-02

**Status tag added.** Rejected 2026-09-10 (above); it only lacked a checkbox and status tag.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.
