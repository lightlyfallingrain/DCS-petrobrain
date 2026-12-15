# MI-10 — review (plan Stage 5)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch `feature/mi10-kneeboard-sync`, reviewed at `ae52f71c` against `plan.md` Stage 5 as amended
(U1, U3, A1-A8) and `mi10-implementation.md`.

**Self-review.** Performed by the main loop in the Reviewer role (non-agentic session) on the code
it wrote as Implementer. Mitigation: worked from `git diff main..HEAD` and the plan on disk, walked
the checklist item by item, re-traced every page-side edit path by reading the code that mutates
nav rows and brief sections, and re-ran the counterfactuals. It is still not an independent read;
the browser wiring is where an independent eye would add most.

### Review Summary

Scope matches Stage 5 as amended, no more: MI only, no RC change, no Petrovich behaviour.
Responsibility sits right: the store owns revision and per-section merge on disk; the server owns
validation; `edit-sync.js` owns the hold/adopt rules; the page only wires them. Checklist:

- **Accepted decisions:** the ledger script finds no `**Answered` lines (this plan writes
  "settled"), so read by hand. U1 per mission — built (files per key, no `run_id`). U2 — RC's
  side; MI only ever sends a well-formed key (`chartMissionKey`). U3 (a) — built
  (`save_brief_section`, per-section routes, test "two devices writing different sections keep
  both"). A1-A8 — each built; A3's two rules each have a named JS test that goes red without its
  guard (re-run here).
- **Finite floats at the parse:** `parse_constant` + `parse_float` (`isfinite`); tests for `NaN`,
  `-Infinity`, `1e999`. Client checks `revision` is a finite number.
- **Types/lint/tests:** `ruff format --check`, `ruff check`, `mypy src` strict clean;
  `fast-tests.sh mission-interpreter` 269 passed; `node --test` 22 passed.
- **Tuning:** the three new constants (poll 1.5 s, write pause 0.4 s, fetch timeout 5 s) change
  the page, not Petrovich; outside body-layer, noted in place. No defaults.toml involved.
- **Pruned comments:** two blocks (`server.py` `run_id`; `index.html` nav/brief storage keys). Read
  what left: no date, quote or measurement removed; the MI-9 "Decision U1" reference is kept and
  marked superseded by MI-10 U1 in `server.py`. No boundary case lost (the storage-failure posture
  they described no longer exists).
- **Grep the mechanism's call site, not the file list:** every `saveBriefEdits(` call passes an id
  (3 sites); both `editableSection(` callers go through `sectionEdits`, which carries `id`; every
  nav-row mutation (`onNavFieldCommit`, `onNavLegCommit`, row delete, row insert) ends in
  `runNavRecomputeNow`, which is what sets `navChangedThisEdit` — so the Done-restore cannot drop a
  real change.
- **No debug output, no TODO; new files staged.**

### Required Fixes

- **Count in the implementation report was wrong** — it said "13 bad requests"; collection shows
  14 (`test_bad_requests_are_400_and_store_nothing`), plus 4 wrong-shaped-path cases. Fixed in
  `mi10-implementation.md` (decomposition stated). Prose only, no code impact.

### Optional Refinements

- **`navStateBeforeEdit` held the same object as `navEditState`** — safe today (every in-place row
  change also sets `navChangedThisEdit`, so the restore never runs after a mutation), but it relied
  on that coupling. Now `cloneJson(...)`. Applied.
- **A server whose edit files went backwards** (readings directory wiped while a device stays open)
  answers a lower revision, which `decideSnapshot` ignores until that device reloads. Same "never
  regress" rule as RC's. Not worth handling for a single-user LAN tool; noted only.
- **The page's Done-restore and per-section redraw have no automated test** — there is no DOM
  harness in MI. Stage 6's two-device check is the first real exercise of them; the test card
  should name both (open Edit on the tablet while the desktop edits, press Done with no change;
  edit different sections on each device).
- **Old `localStorage` edits from MI-9 are not migrated** — worth one line to the user, since any
  brief edits made in a browser before this merges will not reappear.

### Verdict
APPROVED WITH MINOR FIXES (both applied in the same commit as this report).

### Review Confidence
Full read of the diff (server, store, sync core, page, tests). Browser behaviour not exercised —
no harness; deferred to Stage 6 with the user. Self-review, as stated above.

### Re-review: security fix (key gating), 2026-12-15

Self-review of the fix diff only. The check sits after body read and validation, before any
store call, on both PUT and DELETE; reads are untouched. A bad body to an unknown key answers 400
before 404 — harmless. One edge: during `--rebuild`, between `clear` and the re-read of the route
in `PUT /missions/{key}`, `has_route` is briefly false, so a save in that window gets a 404 and the
page shows "edit not saved"; the next save works. Acceptable for a dev flag. Tests changed only in
the fixture and in what "nothing stored" means (edit files, not the directory, since `_KEY` now
has a stored route) — the assertions' intent is unchanged. Module docstring updated.

Verdict: APPROVED.
