---
name: project_hq_chart_layers_stage3_4_sheetstore_lock_verified_by_stress
description: raster-chart-viewer's sheets.SheetStore (HQ chart layers, RC-4 Stage 3) is one of the few cases in this project's history where a ThreadingHTTPServer-plus-shared-state design held a lock for every public method's whole duration from the first draft, and a direct stress test (16 threads x 400 iters hammering create/add_marks/publish/bin/list) found zero races -- a counter-example worth citing when judging whether a new shared-state class needs the same stress-test treatment before trusting "it's locked" from a read alone.
metadata:
  type: project
---

Reviewed Stage 3/4 of `plans/hq-chart-layers/plan.md` (commits `eee6b7ab`/`e3301a9c`).
`raster_chart_viewer/sheets.py`'s `SheetStore` is per-terrain, lock-guarded, and every public
method (`create_draft`, `add_marks`, `publish`, `bin`, `list_since`, `has_sheet`, the `revision`
property) takes `self._lock` for its *entire* body, including the parse/validate work inside
`add_marks` and the `_persist()` call inside `publish`/`bin`. This is exactly the design this
project's `dod/project_recurring_threadinghttpserver_shared_state_race.md` recommends as a standing
checklist item ("does this design put a background thread and a request-serving thread against the
same mutable object? If so, say in the plan/implementation log whether it is locked and how that
was verified") -- except here it was the Implementer's first draft, not a Reviewer-found fix.

Per `feedback_reproduce_thread_safety_claims_dont_just_read_them.md`'s standing instruction, I did
not take "every method holds the lock for its whole duration" as settled from reading alone. Wrote
a standalone script (no pytest, no HTTP layer -- direct `SheetStore` calls from 16
`threading.Thread`s, 400 iterations each, hitting `create_draft`/`add_marks`/`publish`/`bin`/
`list_since` in a loop, including deliberately running into and recovering from the
`too_many_sheets` 429 cap) and ran it. Result: zero exceptions other than the expected 429, zero
sheets missing from the persisted JSON file after the run, the file parsed clean. The design held.

**How to apply:** this is the counter-example to cite when a new PR claims "it's locked, see the
`with self._lock:` on every method" -- the claim can be true and still worth an independent stress
run, because the *previous* six-plus occurrences of this defect class all had code that looked
locked on a skim too (a counter mutated outside the lock, a sweep over a live collection, etc.).
The cheap test here (a ~100-line script, a few seconds to write and run) is the same shape as the
`TileCache` stress script that found the RC-1 race -- reuse that shape rather than re-deriving it:
spin N threads hammering every public method in a loop, force the store into interesting edge
states (here: the published-sheet cap) rather than only the happy path, and check both "no
exception" and "the end state matches what should have happened" (here: every published sheet is on
disk, nothing lost).
