### Review Summary

Branch `feature/mi-brief-edit-all` (53e93fad), one commit on top of main, scope strictly
`mission-interpreter/static/index.html`. No plan.md exists (UI-only, no Petrovich behaviour —
correct call per the brief). Reviewed against the verbatim user request and the existing nav-plan
edit pattern in the same file.

Scope check against the request:
- Mission, Flight, Loadout, Threat, Weather — each got a plain textarea via `textSection`, no
  validation, matches "no checks, no logic." Confirmed by reading `textSection`.
- Allied operations (flights/notes/friendly-ground), Comms, Navaids — each got row add/edit/delete
  via `tableSection`/`renderEditSubTable`, reusing the nav-plan's own CSS classes
  (`nav-btn`, `nav-row-edited`, `nav-row-separator`, `nav-insert-btn`) rather than inventing new
  ones — satisfies "do not reinvent the wheel."
- Departure and Radio presets were correctly left non-editable — not named in the request, and
  not touched.
- Edit button per section, top-right of its own frame: `editableSection` puts the button in
  `.sec-header`, one call site per section. Matches "each frame will have edit/done button."

Correctness checks performed:
- **XSS**: every `el()` call still sets `attrs.text` via `node.textContent` (line 134-142,
  unchanged). All four `innerHTML` writes in the file are `= ""` clears only (lines 664, 757, 823,
  985) — no data is ever written via `innerHTML`. Clean.
- **Stale closures after insert/delete**: `renderEditSubTable`'s insert/trash handlers call
  `redraw()` after mutating `rows`/`state.tables[sub.id]` (lines 909-913, 941-945), which fully
  rebuilds the section body (`editableSection`'s `redraw`, line 821-825) and rebinds every listener
  against the post-mutation array. No listener survives across a mutation holding a stale index —
  same discipline as the existing `renderNavTableEditable`/`onNavRowDelete`/`onNavRowInsert`
  pattern it was modeled on.
- **Draft vs saved state**: `briefDrafts[id]` is created once per section on first entry into edit
  mode with nothing saved (`tableSection`, line 970: `briefDrafts[id] || (briefDrafts[id] = ...)`),
  and `briefEdits[id]` is only set inside `commit()`, itself only called from an input/insert/delete
  handler. Toggling Edit→Done with zero edits never calls `commit()`, so nothing is written to
  `briefEdits` or localStorage — matches the "Edit→Done without a change stores nothing"
  requirement. Confirmed by reading the call graph, not re-run (a headless check already covered
  this per the task brief).
- **localStorage junk tolerance**: `loadBriefEdits` catches parse errors and rejects non-object/
  array JSON (lines 790-799, mirrors `loadNavEditState`'s posture). `savedTables` additionally
  back-fills any sub-table missing or non-array (line 863-871), so a hand-edited or partially
  written key degrades to empty rows rather than throwing.
- **Key scheme**: `brief-edit:<page.key>:<page.run_id>` (line 787) matches the nav-plan's
  `nav-edit:<page.key>:<page.run_id>` (line 381) — same per-run-id invalidation on a new MI run,
  no new convention introduced.
- **Regression to existing rendering**: `renderFlight`/`renderLoadout`/`renderWeather`/
  `renderAlliedOperations` were refactored into `*Lines`/`*Cells` extraction helpers plus the
  original render wrapper calling them (e.g. `flightLines` extracted from `renderFlight`, `renderFlight`
  now just maps lines to `div.mono` children — diff shows the output-producing code moved
  unchanged, not rewritten). Walked the diff for all four and confirmed each still produces the
  same DOM shape it did before (same classes, same per-line/per-cell text). `renderThreat`,
  `renderNavaids`, `renderComms` were not touched structurally — only called from the new
  `renderOriginal` closures, so their own output is unaffected.
- **No comment pruning occurred** in this diff (checked via `git diff | grep` for removed `//`/`/*`
  lines) — nothing to verify under the comment-pruning rule.
- No new dependency, no coordinate math, no float parsing from outside the process, no behaviour-
  affecting constant, no DCS-internals claim — none of those checklist items apply to this change.

No Python files touched; mission-interpreter's `ruff`/`mypy`/`pytest` commands have nothing to run
against a static HTML/JS file. The headless browser check (edit, insert, delete, reload
persistence, no page errors) already passed per the task brief and was not re-run.

### Required Fixes
(none)

### Optional Refinements
- `renderEditSubTable`'s per-keystroke text-input handler calls `saveBriefEdits` (a `JSON.stringify`
  of the whole `briefEdits` object) on every `input` event, unlike the nav-plan fields which were
  deliberately moved to blur/Enter-only recompute in the immediately preceding commit
  (a93456b9) to avoid per-keystroke work. Here the per-keystroke cost is only a local
  `JSON.stringify`/`localStorage.setItem`, not a network recompute, so it is not the same problem
  — but if a Comms/Notes table ever grows large, batching the save to blur would cost nothing and
  match the project's own just-established precedent. Optional, not a blocker.

### Verdict
APPROVED

### Review Confidence
Full read — entire diff read against the request and the existing nav-plan pattern; the one
headless-check item named in the task brief was taken on faith as already covered, not re-run.
