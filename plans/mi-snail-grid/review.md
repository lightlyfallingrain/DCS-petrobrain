### Review Summary

Branch `feature/mi-snail-grid` (tip `5296873a`), fast-forwarded cleanly from local `main`
(`82d71459`). One commit, no `plan.md` (spec is the user's own words, quoted verbatim in the
commit message and `body-layer/ROADMAP/BL-B155.md`) — reviewed against those words directly, by
hand, since there is no `U<n>`-id plan to ledger.

Adds the Soviet "snail" grid reference as a second coordinate format alongside MGRS:

- `dcs-coords/src/dcs_coords/snail.py` — the pure math (3x3 clockwise-spiral digit layout,
  recursive, origin at the MGRS 100 km square's own SW corner, reference = cell centre),
  `dcs_to_snail`/`snail_to_dcs`/`mgrs_to_snail`/`snail_to_mgrs`.
- `mission-interpreter/src/coords/__init__.py` — `SNAIL_DEPTH = 6` (137 m cell, ≤69 m from any
  point, meeting the user's "100 m precision"), `position_to_snail`/`mgrs_text_to_snail`.
- `mission-interpreter/src/nav_edit/snail_input.py` — short-form (`"CU 5-8-2"`) vs. full-form
  (`"37S CU 5-8-2"`) input parsing, zone/band taken from the preceding resolved row's context.
- `mission-interpreter/src/service/nav_edit.py` / `server.py` — a third `defined_by` kind,
  `"snail"`, alongside the existing `"mgrs"`/`"leg"`; a snail-typed row is placed at its cell
  centre and keeps the typed depth (not re-deepened to 6).
- `mission-interpreter/static/index.html` — the MGRS | Snail toggle at the top of the Navigation
  plan, remembered in `localStorage`; one column shown at a time, always in short form.
- `body-layer/ROADMAP/BL-B155.md` — files the spoken form (Petrovich/STT) as a later, separate
  stage, correctly out of scope here.

**Verified by hand against the spiral layout** (traced `_CELL_OF_DIGIT`'s digit→(col,row) map
against the user's own `1 2 3 / 8 9 4 / 7 6 5` ASCII, not just the test that encodes the same
claim): 1→top-left, 2→top-mid, 3→top-right, 4→mid-right, 5→bottom-right, 6→bottom-mid,
7→bottom-left, 8→mid-left, 9→centre — a genuine clockwise inward spiral, origin SW, matching the
quoted spec exactly. The user's own worked example (`"37S CU 72728 21106"` → `"37S CU 5-8-2"`) is
in `test_snail.py` verbatim, not just a round-trip-against-itself check.

Traced the MGRS/short-form split across the whole chain, not just the file list (the project's
own standing check, after the precise-position-belief miss): `snail_input.complete_snail` resolves
a context-less short form to `None` (refused, never guessed) and takes the zone/band from
`context_mgrs.split()[0]` when one is known; `_resolve_snail_waypoint` keeps the row's own typed
depth as `resolved.snail`, never silently deepening it to `SNAIL_DEPTH`; the front end's
`navCoordText`/`navSnailShort` always render the short form regardless of mode or typed depth, and
the mode toggle swaps the displayed column rather than showing both — all three of the user's own
quoted constraints ("accept both", "show short form", "display one, not both") are wired, not
just file-present.

Checked `raster-chart-viewer/static/grid.js`'s existing snail overlay (RC-3, already on `main`,
not part of this diff) for agreement: it draws only unlabelled thick/thin dividers at thirds/
ninths, no digits, so there is no digit-layout claim in it to disagree with; the thirds-split
itself is symmetric and carries no origin dependency, so the NW-corner local drawing origin used
for screen-space rotation does not conflict with `snail.py`'s SW-corner geographic origin.

### Required Fixes

None.

### Optional Refinements

- `dcs-coords/CLAUDE.md`'s "Structure" section lists every module under `src/dcs_coords/`
  (`__init__.py`, `projections.py`, `mgrs.py`, `arrays.py`) but not the new `snail.py` — a
  one-line addition, no functional effect, worth picking up whenever that file is next touched.

### Checks run

- `ruff format --check` / `ruff check` — clean, both `dcs-coords` and `mission-interpreter`.
- `cd dcs-coords && mypy src` (world-model's venv, strict) — clean, 5 files.
- `cd mission-interpreter && mypy src` (own venv, strict, `mypy_path` resolving `../dcs-coords/src`
  against this worktree) — clean, 53 files.
- `pytest dcs-coords/tests -q` — 51 passed.
- `pytest mission-interpreter/tests -q -m "not slow"` — 461 passed, 5 skipped (pre-existing
  skips, unrelated to this change — real-sample/live-Ollama guards).
- New tests read, not just run: `test_snail.py`'s worked example/spiral/malformed-reference/
  depth-bound/far-edge-clamp cases; `test_nav_edit_snail_input.py`'s accepted/refused forms and
  the context-required case; `test_service_nav_edit.py`'s snail-row resolution (depth kept as
  typed, MGRS at the cell centre, bearing/distance still computed) and refusal cases;
  `test_schema_pilot_brief_page.py`'s read-only-row snail derivation from a stored MGRS.

### Verdict
APPROVED

### Review Confidence
Full read — every changed file read in full (not just the diff hunks for `pilot_brief_page.py`,
`nav_edit.py`, `server.py`, `index.html`'s nav-table section), all four checks run from inside
each subproject, new tests read and judged for what they actually assert rather than taken on
their names.
