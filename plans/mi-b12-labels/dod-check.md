# DoD Check: mi-b12-labels

*Video game add-on context: DCS World hobby add-on; nothing here touches real hardware.*

Non-agentic mode: DoD performed by the main loop (self-check). Branch `feature/mi-b12-labels`,
tested tree `0ebf3a8f` (later commits: docs, roadmap, notes, this report).

## Verdict: PASSED

| Criterion | Result |
|---|---|
| Touched subprojects (`git diff --name-only main..HEAD`) | `mission-interpreter`, `raster-chart-viewer` |
| MI: ruff format/check, mypy --strict (55 files), full suite, node | PASS — 582 passed, 5 skipped; node 22 passed |
| Viewer: ruff format/check, mypy --strict (15 files), node | PASS — node 359 passed |
| Viewer: full pytest | 475 passed, 1 skipped, **1 failed**: `test_put_fit_gate_not_passed_is_409_and_not_written` — fails only because macOS's filesystem is case-insensitive (checked directly); not this branch's code (diff touches `sheets.py`, `hq-sheets.js`, `drawing.js`, tests). Filed as [[RC-B15]]. Accepted as not a blocker for this branch. |
| Debug output / TODO / staging | none added; tree clean |
| Plan match / scope | Stage 1 + amendments 1–4, each the user's own request; the cancelled task-label idea built nothing |
| Reviewer | APPROVED (review 1 and review 2, self-review) |
| Performance | APPROVED (performance.md) |
| Security | APPROVED (security-review.md) |
| Docs current | `raster-chart-viewer/CLAUDE.md` API index and `plans/hq-chart-layers/plan.md` mark schema now name `fill`; plan "Risk" updated for 4 km tags |

## Accepted decisions
- **U1** label size = WP circle diameter (1200 m) — built, `test_each_waypoint_is_labelled_wp_n_beside_its_circle`.
- **U2** ground text = up to 3 categories `armor`/`AAA`/`SAM`/`INF` ("just use armor for now") —
  built, `test_ground_label_is_up_to_three_main_categories`.
- **U3** no callsign → aircraft type — built, then superseded by amendment 2 (callsign over type),
  `test_allied_flight_without_callsign_is_labelled_by_type_or_not_at_all`,
  `test_tag_puts_the_aircraft_type_below_the_callsign_inside_the_box`.

## Acceptance boundary
Fixtures cannot reach: the real viewer's rendering (box fit around real glyphs, backdrop contrast,
tag overlap between nearby groups), a real fit's edge (tags refusing a layer), and readings stored
before this branch (they need `--rebuild` for ground callsigns and the full type mix).

**Acceptance: PENDING (desk check)**, `#needs-flight` on [[MI-B12]]: redeploy the viewer from
`main` on Windows, restart MI on `main` with `--rebuild` once, draw FPL and allied layers, read the
tags.

## Harvest
`notes/dcs-visualization-and-ui-integration.md`: tags over plain labels; macOS case-insensitivity.

## Next-milestone check
Changes nothing downstream; [[RC-B15]] filed.
