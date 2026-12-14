### Performance Review

Batch: Stage 1 (world-model `/mgrs_to_position` + mission-interpreter `nav_edit`/`nav-recompute` +
static page edit mode) · `main` (`e76afb3e`)..`a0f2bb28` (fast-forwarded from
`worktree-agent-a131196831d8e1a2f`'s stale `e76afb3e`)

Context: pilot brief page (desk/pre-mission use), not a Petrobrain Runtime hot path — no hard
real-time budget applies yet. Debounced ~400 ms per edit, typical routes 5–15 WPs.

### Findings

#### WP0's MGRS is re-resolved via `describe_position` on every single recompute call
- **Location:** `mission-interpreter/src/service/nav_edit.py` `recompute_nav_table` → `_mgrs_for`
  (unconditional call at the top of every invocation)
- **Risk:** `recompute_nav_table` runs once per debounced `POST /nav-recompute` — every ~400 ms
  while the pilot types, and immediately (no debounce) on every row insert/delete. WP0 is the
  stored route's own first point, explicitly read-only/never-editable for the lifetime of a run
  (`route.json` untouched by Stage 1). Its MGRS string cannot change between two calls for the
  same `key`/`run_id`, yet every call pays a full `describe_position` round trip for it —
  136.8 ms mean / 497.7 ms p95 against `syria-full` (`world-model/research/
  2026-10-05-performance-review.md`, cited in `MI-B3`). That is one guaranteed, wholly wasted
  lookup on every edit, stacked in series ahead of the per-row work below.
- **Action:** NOW
- **Mitigation:** Cache WP0's resolved MGRS for the life of one `(key, run_id)` — e.g. a small
  dict on `RunManager` (same lock discipline as `_run_seq`), invalidated the same way `run_id`
  already invalidates stale edit state, or simply computed once by the `GET /brief/current`
  handler and threaded through to `nav-recompute` instead of re-derived. This is a one-line-of-
  reasoning fix (the value is already known to be immutable per the plan's own wording) and
  removes a fixed ~140–500 ms tax from every request for free — proportionally the largest single
  item in the per-request latency for a short route.

#### Serial, per-row `describe_position` calls for blank-`place_name` rows
- **Location:** `mission-interpreter/src/service/nav_edit.py` `recompute_nav_table` →
  `_resolve_waypoint` → `_lookup_place_name`, called once per row with a blank `place_name`,
  in a plain `for` loop (no concurrency)
- **Risk:** Each such call costs the same 136.8 ms mean / 497.7 ms p95 as above. A route where
  several rows are freshly inserted (blank place name by construction) stacks these serially: at
  the stated 5–15 WP scale, worst case (all blank) is ~5–15 × ~137 ms mean (~0.7–2.1 s) up to
  5–15 × ~498 ms p95 (~2.5–7.5 s) for one edit's recompute. That is a believable, perceptible
  pause after typing — not a budget violation (no real-time constraint here, and this is
  desk-only), but close to what a pilot would read as "did this hang?" at the high end.
  `world-model`'s API server is single-threaded by design (one shared, non-thread-safe
  `sqlite3.Connection` — `world-model/CLAUDE.md`), so fanning these out concurrently from
  mission-interpreter's side would not shorten the server's own serial processing time, only
  remove per-call round-trip overhead (measured elsewhere at 0.29 ms — negligible next to
  describe_position's own cost). This is the same shape as the already-filed `MI-B3` backlog
  item ("one serialized HTTP call per item"), at a much smaller N and with no measured real
  latency yet.
- **Action:** MONITOR
- **Mitigation (if it becomes NOW later):** none needed today — per the "measure n before scaling
  anything by n" lesson, do not pre-optimize off a reasoned worst case. If live use shows typing
  pauses that bother the pilot, measure the real blank-row count on a real edit session first,
  then decide between (a) accepting it as a desk-time cost, (b) a short "resolving…" indicator
  on the row instead of a silent wait (UX fix, not a performance fix), or (c) revisiting MI-B3's
  own conclusion that concurrency belongs client-side only if world-model's server threading
  model changes.

#### `/mgrs_to_position`'s out-of-theatre bbox check
- **Location:** `world-model/src/api/server.py` `_mgrs_to_position_response` →
  `store.reader.feature_layer_bbox(conn, kinds=None)`
- **Risk:** None credible. `feature_layer_bbox` is a single `MIN`/`MAX` aggregate over the
  `feature_bbox` R*Tree index — no feature-row materialization, no full-dataset iteration. Cost
  is effectively constant regardless of store size. The shared `conn` is opened once per server
  process (closure-captured), not reopened per request.
- **Action:** none (confirmed cheap, no mitigation needed)

#### Debounce interval and request pile-up
- **Location:** `mission-interpreter/static/index.html` `scheduleNavRecompute`/
  `runNavRecomputeNow`
- **Risk:** 400 ms debounce on keystrokes is a sane interval and clears any pending timer before
  rescheduling, so rapid typing cannot pile up multiple in-flight requests from that path alone.
  Structural edits (row insert/delete) bypass the debounce and fire immediately via
  `runNavRecomputeNow`, with no `AbortController` to cancel a still-in-flight previous request —
  two rapid structural edits (e.g. insert, then immediately delete) can have their responses
  arrive out of order, and the later-starting request's `then` callback would unconditionally
  overwrite `navEditState.recomputed` even if it resolves first. This is a **correctness/UX risk
  from latency**, not a performance-budget violation by itself (and is Reviewer's domain, not
  this pass's), but is only _reachable_ because per-call latency is in the hundreds-of-ms to
  seconds range — flagging it here so it isn't lost between roles.
- **Action:** MONITOR (flag for Reviewer; not a performance fix)

### Verdict
APPROVED — MONITOR
