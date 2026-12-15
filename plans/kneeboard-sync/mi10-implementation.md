# MI-10 — implementation (plan Stage 5)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch `feature/mi10-kneeboard-sync`, base `main` `4a2b541d`. Performed by the main loop in the
Implementer role (non-agentic session). Built against `plan.md` Stage 5 as amended: U1 (per
mission), U3 (brief per section, settled "a"), A1-A8.

### Implementation Summary

The brief page's edits (eight brief sections, the Navigation plan) move from `localStorage` to the
MI service, one pair of files per mission key, each with a revision counter. Every device polls
both documents every 1.5 s and writes its own changes after a 400 ms pause; brief sections are
written one at a time, the Navigation plan whole. A poll never changes a section or plan that is
being edited on this device or whose write is unanswered, and never applies a document older than
this device's own last answered write (A3). The embedded chart viewer gets
`?mission=<first 12 of the key>` (A6).

### Files Changed

- `mission-interpreter/src/service/store.py` — `load_edits`/`save_edits`/`save_brief_section`,
  `EditsFileError`, `is_valid_section_id`, `MAX_BRIEF_SECTIONS` (64); one lock around every
  revision read-bump-write; `clear` (`--rebuild`) now keeps the two edit files and removes the key
  directory only when nothing is left (A7).
- `mission-interpreter/src/service/server.py` — `_EDITS_RE` routes: `GET .../edits/brief|nav
  [?since=]`, `PUT`/`DELETE .../edits/brief/{section}`, `PUT`/`DELETE .../edits/nav`; new
  `do_DELETE`; `_read_json_body` with body cap, drain-before-400 and `NaN`/`Infinity`/overflow
  rejection; `_check_nav_edits` (top-level shape, A5); module docstring route list; the `run_id`
  comment now says it no longer scopes edits.
- `mission-interpreter/static/edit-sync.js` (new) — the pure core: `decideSnapshot`,
  `mergeBriefSnapshot`, `decideNavAdopt`, `createCoalescingSender`, `makeSequentialQueue`,
  `fetchWithTimeout`, `chartMissionKey`, `briefEditsFrom`/`navEditsFrom`.
- `mission-interpreter/static/index.html` — loads `edit-sync.js`; "Shared edits" block replaces the
  `localStorage` nav load/save; brief load/save replaced by per-section sender and merge;
  `editableSection` registers each section's `isEditing`/`redraw` and re-merges on Done;
  `onNavEditToggle` restores the pre-Edit plan on Done with no change instead of writing it;
  `load()` fetches both documents before the first render (A4) and starts the poll;
  `chartViewerSrc` takes the key.
- `mission-interpreter/CLAUDE.md` — the `node --test` command.

### Tests Added

- `tests/test_service_edits.py` (new, 48): store — unseen key writes nothing, revision bumps
  (reset included), restart survival, per-key isolation, **a section write keeps the other
  sections (U3)**, section removal, malformed ids (incl. trailing newline, `../x`), section cap,
  concurrent writes lose nothing, unreadable file → `EditsFileError`, `clear` keeps edits / removes
  an otherwise empty directory; HTTP — unseen-key GET, PUT/GET/`since`, two devices two sections,
  DELETE as reset, nav round trip and reset seen by a poller, wrong-shaped paths 404 (4), 14 bad
  requests 400 with nothing stored (incl. `NaN`, `-Infinity`, `1e999`), waypoint cap boundary,
  over-cap body is a 400 not a reset, unreadable file 500 and left untouched, the page loads and
  the service serves `edit-sync.js`.
- `tests/js/edit-sync.test.mjs` (new, 22): each A3 rule by name (held while editing, held when
  older than own write — brief and nav), never regress, revision-only, malformed answers, reset
  adoption, merge does not mutate, coalescing (burst → one send, never two in flight, failure
  clears pending), FIFO queue order, fetch timeout, chart key.

Counterfactuals run (restored by checksum): disabling the editing hold turns the two "held while
editing" tests red; disabling the own-revision guard turns the two "older than own write" tests
red; removing the store lock fails the concurrency test 3 of 3 runs.

### Checks

mission-interpreter: `ruff format` clean, `ruff check` pass, `mypy src` (strict) pass,
`fast-tests.sh mission-interpreter` 269 passed, `node --test tests/js/*.test.mjs` 22 passed,
`node --check` on `edit-sync.js` and the page's inline script pass.

### Decisions made while building (local, reversible)

- **`PUT` to `/missions/{key}/edits/<other>`** falls to the existing `PUT /missions/{key}` match and
  is a 400 "not a valid mission key", not a 404 — existing routing, left as is.
- **No `localStorage` clean-up of the old MI-9 entries** (plan: "courtesy, not a requirement").
  Removing them deletes data with no gain; they are simply no longer read.
- **Old `localStorage` edits are not migrated** to the server. Any brief edits made on `main`
  before this merges stay in that browser and are not shown. Said here so it is not a surprise.
- **Done with no change restores the plan as it was before Edit** (nav) rather than writing a
  fresh copy; a section's Done re-runs the merge. Both so merely opening Edit never overwrites
  another device's newer change.
- **Write failures are shown** (`showError`), unlike today's silent `localStorage` failure; the
  next poll puts the server's version back on screen.
- Adopted server values are deep-copied: the edit code mutates rows and cells in place.

### Notable Discoveries

- `json.loads(..., parse_constant=...)` does not catch `1e999` (→ `inf`). Added `parse_float`;
  memory `.claude/agent-memory/implementer/feedback_parse_constant_misses_overflowing_float.md`.
  RC's mission-layer routes check `isfinite` per field after parsing, so they are covered for the
  fields they read.
- MI's `_KEY_PATTERN.match` with `$` accepts a trailing newline (`"a"*64 + "\n"`). Not reachable
  from an HTTP path (a raw newline cannot be in the request line, `%0A` is not decoded), so not
  fixed here; the new section-id check uses `fullmatch`.
- `fast-tests.sh` and the commit gate run no `node --test` for any subproject (RC included); the JS
  tests run only by hand.
- **Not verified in a real browser.** The page wiring (render order, per-section redraw, the
  Map-tab nav float re-render) has no harness; Stage 6 (two devices) is the first real check.

Pruned: 2 comment blocks (`server.py` `run_id`, `index.html` nav storage key / brief storage).

### Security change request (user choice "C", 2026-12-15)

`_handle_write_edits` answers `404` for a key with no stored mission (`store.has_route`), checked
after the body is read so the client gets the 404, not a reset. Reads stay open (they write
nothing). Test fixture now stores a route for `_KEY`; the "nothing stored" assertions check the two
edit files instead of the key directory; the unseen-key GET test uses `_OTHER_KEY`; new
`test_writes_for_a_key_with_no_stored_mission_are_404_and_store_nothing` (4 cases: PUT/DELETE ×
brief/nav). Counterfactual: with the check disabled all 4 go red; restored by checksum.
`fast-tests.sh mission-interpreter` 345 passed (the run picked up more touched tests than before);
ruff, mypy strict clean.
