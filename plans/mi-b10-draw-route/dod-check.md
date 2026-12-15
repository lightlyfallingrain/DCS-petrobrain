# DoD Check: mi-b10-draw-route

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Non-agentic mode: DoD performed by the main loop (self-check). Branch `feature/mi-b10-draw-route`,
tested tree `ba7980e1` (code unchanged after it; later commits are roadmap/notes/report files only).

## Verdict: PASSED

| Criterion | Result |
|---|---|
| Touched subprojects (from `git diff --name-only main..HEAD`) | `mission-interpreter` only |
| ruff format / ruff check | PASS |
| mypy --strict (`cd mission-interpreter && .venv/bin/mypy src`) | PASS, 55 files. The `/dod-check` script's FAIL is its root-CWD form (`mypy mission-interpreter/src`), which drops `mypy_path` and reports the phantom `dcs_coords` import-not-found — reproduced, and main's root form shows the same; root `CLAUDE.md` "Subprojects" names this trap |
| Full suite `fast-tests.sh --full mission-interpreter` | 541 passed, 5 skipped |
| `node --test tests/js/` | 22 passed |
| Debug output | Script's 2 hits (`runs.py:241`, `__main__.py:153`) are pre-existing CLI output; 0 added by this diff |
| TODO/FIXME, error suppression, staging, agent-memory path | PASS |
| Plan match / scope | Single stage as planned; viewer untouched |
| Reviewer required fixes | none (review.md APPROVED, self-review) |
| Performance | APPROVED — MONITOR (performance.md) |
| Security | APPROVED; one low-risk finding accepted by the user, (A) (security-review.md) |

## Accepted decisions
- **U1** (labels) — deferred by the user ("later") to **[[MI-B12]]**, filed this commit.
- **U2** (sizes) — built: `WAYPOINT_RADIUS_M = 300.0`, `LINE_WIDTH_M = 64.0`;
  `test_marks_are_one_circle_per_row_then_one_line_in_row_order`.
- **U3** (new sheet per press) — built: `draw_route` always creates; no bin/replace;
  `test_draw_route_creates_adds_marks_and_publishes`.

## Acceptance boundary
Fixtures use a fake viewer and a synthetic mission whose theatre has no MGRS projection, so they
cannot reach: the real viewer's fit and seam splitting, whether the theatre string matches the
viewer's terrain name on a real mission (it is the same string the Map tab already uses), a
multi-waypoint route resolved by real MGRS, and how 300 m / 64 m black look on the real chart.

**Acceptance: PENDING (live desk check)**, `#needs-flight` on [[MI-B10]]: run MI and the chart
viewer (with the mission's theatre fitted), open the brief page, press **Draw on map**, open the
Map tab → one "FPL" layer, black circles on every waypoint, joined in order. Press again → a second
FPL layer. Stop the viewer and press → error bar names the chart viewer.

## Harvest
- `notes/dcs-visualization-and-ui-integration.md`: viewer has no CORS (call via own server);
  sheet API's 512 m default line width.
- Recurring-fix check: no required fixes, nothing to match.

## Next-milestone check
Changes nothing downstream; [[MI-B12]] (labels) is the only follow-on.
