### Performance Review

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Batch: Stage 1 (only stage) · `b18b9222..472dd852`. Non-agentic mode: performed by the main loop
that wrote the code (self-review, from the diff on disk).

Frequency: **per button press** — a human action, seconds to minutes apart. No tick, poll or
per-request hot path is added; the brief page's polling and the viewer's poll are unchanged.

### Findings

#### Shared nav resolution per press
- **Location:** `server._resolve_nav_request` → `recompute_nav_table` (world-model calls per row).
- **Risk:** none new — the same work Send and nav-recompute already do per press; WP0's MGRS is
  memoised in `RunManager.wp0_mgrs`.
- **Action:** none.

#### Three sequential viewer exchanges per press
- **Location:** `chart_route_sender.draw_route` — create, marks, publish (+ DELETE on failure).
- **Risk:** latency = 3 LAN round trips (ms each) plus the viewer's mark parsing. The one costly
  part on the viewer is the polyline seam split inside `SheetStore`'s lock; it was measured at
  2.1–3.2 ms per segment before RC-4 added the segment-bbox piece filter
  (`chartfit.split_segment`, "Only the pieces whose box the segment's own box touches";
  `.claude/agent-memory/performance-reviewer/project_rc4_piece_scan_and_watch_reread_cost.md`).
  n here is the route's waypoint count: MI-authored routes are typically single-digit to low-tens
  of waypoints (not measured on a corpus — basis: the synthetic fixture and the nav table's purpose),
  so ≤ ~0.1 s even at the pre-filter cost. The pathological cap (500 rows) at pre-filter cost
  would be ~1.5 s, still under `SEND_TIMEOUT_S` 3 s, and the viewer refuses that size anyway
  (502 marks > 500-mark cap, review.md).
- **Action:** MONITOR. If a timeout ever appears on Draw, measure `add_marks` on the real fit
  first.

#### Allocation
- **Location:** `rows_to_marks` builds two small lists per press.
- **Risk:** none at per-press frequency.
- **Action:** none.

### Verdict
APPROVED — MONITOR
