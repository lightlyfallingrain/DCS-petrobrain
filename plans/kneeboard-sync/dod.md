# Definition of Done — RC-5 (Stages 1-4): kneeboard sync, chart-viewer side

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

**Verdict: PASSED**, scoped to tip `543d2539f3bd5a6794ad966980b8bc702b40a35a` on
`feature/kneeboard-sync` (worktree `/home/sg/Code/DCS-petrobrain-rc5-dod`,
`review/rc5-dod` for this DoD pass's own commits). If the branch moves after this sha, this
verdict is stale and does not carry forward.

**Scope**: `plans/kneeboard-sync/plan.md`'s Stages 1-4, in `raster-chart-viewer/` only. Stage 5
(mission-interpreter's brief-page side, `[[MI-10]]`) and Stage 6 (overall two-device manual
acceptance) are explicitly out of this pass's scope — see "Acceptance boundary" below.

## Acceptance boundary — what this pass's fixtures structurally cannot reach

Every check below runs against synthetic fixtures (`tests/fixtures/`) or a throwaway local server
instance, never the live Windows DCS machine, never a real browser, never two real devices. That
leaves two things no amount of fixture testing can settle, named here so a green DoD is never
mistaken for a flight pass:

1. **Whether a stroke drawn on one device actually renders on another device's canvas, and how it
   feels.** The HTTP mechanism (ops apply, revision bump, poll sees the new revision, snapshot
   replayed) is verified end-to-end by a real two-client probe against a real running server
   (below) — but whether `drawing.js`'s `pollMission`/`onMissionSnapshot` wiring actually redraws
   the canvas in a real browser, and whether the ~1.5-3 s delay feels acceptable at the controls,
   needs two real browsers. This is exactly the class of gap this role's own worked example names
   (`Scan` driving the wrong subsystem, `Cancel Task` speaking a raw id) — code doing exactly what
   it says, against a surface no fixture can observe.
2. **The brief page's own side (`[[MI-10]]`) does not exist yet**, so the real end-to-end flow
   (open the brief on the kneeboard, tap through to the map, see the mission's own layers) cannot
   be tested at all — only the chart-viewer half, reached by typing `?mission=<key>` onto the URL
   by hand.

Both are `#needs-flight` on the roadmap entry and named explicitly on the acceptance card
(`docs/acceptance/2026-12-15-rc5-kneeboard-sync-card.md`, published:
https://claude.ai/artifact/Mm2qBMz8DxyiPD6jwJr79H) rather than silently assumed covered by the
automated suite below.

## Subprojects touched (from the diff, not memory)

`git diff af5eacae..543d2539 --name-only` touches exactly one subproject with code:
**raster-chart-viewer**. `mission-interpreter` gained only two `ROADMAP/` files (no `src/` change)
— `[[MI-10]]`'s own stage was not built this pass (implementer stopped mid-session by an API
safety stop; resumes a separate session). So the full-suite run below is `raster-chart-viewer`
only; there is nothing to run for mission-interpreter.

## Code Quality

- **Format**: `cd raster-chart-viewer && .venv/bin/ruff format --check src tests` → `37 files
  already formatted`.
- **Lint**: `.venv/bin/ruff check src tests` → `All checks passed!`.
- **Type check**: `.venv/bin/mypy src` (run from inside the subproject, per its own CWD-only
  config-discovery rule) → `Success: no issues found in 15 source files`.
- **Full test suite** (`.claude/scripts/fast-tests.sh --full raster-chart-viewer`, pytest-xdist in
  parallel): `452 passed, 2 skipped in 87.90s` — matches `review.md`'s own re-run count exactly
  (+6 over the prior round, the six new RC-B14 tests). **Tested tree's sha: `543d2539`** — a merge
  whose tree matches this sha can skip its own full run.
- **JS suite** (`node --test raster-chart-viewer/tests/js/*.test.mjs`): `356 passed, 0 failed`.
- **Syntax**: `node --check` on `static/drawing.js` and `static/hq-sheets.js` (clean); `send_test_sheet.py`
  parses (`ast.parse`); `send_test_sheet.py --help` run directly, output matches its own docstring
  and confirms `--mission` is required.
- No `TODO`/`FIXME`/`XXX`, no `console.log`/`debugger;`/`pdb.set_trace()`, no bare `except:` in any
  touched file (`grep` across every file in the diff). The three `print()` calls in
  `send_test_sheet.py` are the CLI tool's own user-facing output, not debug leftovers.

## Scope & Correctness

- Implementation matches `plans/kneeboard-sync/plan.md`'s Stages 1-4; Stage 5/6 correctly deferred,
  not silently dropped (`implementation.md`'s own "Implementation Summary").
- `review.md`'s two required-fix rounds are both closed and re-confirmed APPROVED: Required Fix 1
  (unsequenced-ops race, closed with a client-side FIFO send queue — a narrower follow-on hazard
  the fix itself could have opened was checked and found not to apply) and Required Fix 2 (test
  coverage added for the two previously-untested snapshot-amendment rules).
- `security-review.md`: one Required Fix (`[[RC-B14]]`, O(document size) copy-on-write cost) fixed
  the same day, re-confirmed CONFIRMED FIXED by Security's own re-review with a direct measurement
  (~9-24x speedup); one accepted, not-a-blocker backlog item filed (`[[RC-B13]]`, no cap on
  distinct mission-key stores).
- `performance-review.md`: APPROVED — MONITOR. The one real, gradual (not broken) risk — full-
  document reserialize/resend cost scaling with total document size — has a backlog recommendation
  (`[[RC-B4]]`-shaped), not a blocker.
- No invariant from root `CLAUDE.md` violated: DCS stays authoritative (nothing here touches a live
  DCS process at all); no secret/credential/LAN address committed (`grep` for IPs/paths beyond the
  generic placeholders already in docs turned up nothing); `world-model/data/` untouched.
- Accepted-items ledger: `.claude/scripts/accepted-items-ledger.sh plans/kneeboard-sync` →
  *"decisions U1 U2 not yet answered (no **Answered line) -- nothing accepted to check."* Nothing
  to build or defer for this pass.
- `git status --porcelain` on the feature worktree (before this DoD pass's own writes) was clean —
  every file in the diff was already staged and committed.

## Testing

- Core logic covered: `MissionLayerStore`'s op handlers, bounds, atomic persistence
  (`test_mission_layers.py`, 795 new lines); re-keyed `SheetStore` (`test_sheets.py`); new routes
  and the sequential-queue/amendment-rule fixes (`test_server.py`, `drawing.test.mjs`).
- Tests are meaningful, not decorative: reviewer's own re-review confirmed by **mutation** (forcing
  the copy-on-write guard off failed 3 tests; forcing the `"defer"` branch off failed exactly the
  one test naming it) rather than reading alone.
- No existing test broken: full suite green, same count the review round already reported.

## Documentation

- `review.md` findings: both required-fix rounds closed, re-reviewed, APPROVED (final verdict: the
  second review.md section, "APPROVED").
- `security-review.md` / `performance-review.md`: addressed as above.
- `raster-chart-viewer/CLAUDE.md` is current for this change: the mission-vs-terrain re-keying is
  documented in its own "API" section (`/api/v1/missions/<key>/sheets`, `/ops`, `/layers`), module
  docstrings are described, and `tools/send_test_sheet.py`'s own module docstring documents
  `--mission` inline (confirmed against the tool's real `--help` output, not just read).
  `raster-chart-viewer/README.md` was not touched by this feature and does not need to be: its own
  scope (RC-1 Stage 7 live check, RC-4 chart-fit calibration) never described the sheet/ops API in
  the first place, so there is nothing stale in it to correct.
- Non-obvious behaviour: the id-collision asymmetry (create ops reject at 422, mutate/delete ops
  match-by-id with no version check) and the ordering-via-synchronous-response pattern are now in
  `notes/wire-protocol-validation.md` (see "Knowledge harvest" below) rather than only living in
  `implementation.md`.

## Security

`plans/kneeboard-sync/security-review.md` exists; verdict **CONFIRMED FIXED** on the one Required
Fix, no new vulnerability found in the fix itself.

## Unblock condition executed, not just stated

RC-5 Stage 6's own clearing condition — "mission mode is testable by hand via `?mission=<key>` on
two devices" — was executed, not just written down: a throwaway server instance was driven by two
independent HTTP clients simulating two devices (script and real output below). This is the actual
mechanism the acceptance card's test cases depend on; it is not a guess about what the code should
do.

```
$ raster-chart-viewer/.venv/bin/python <two-device probe, see below for full script>
OK: device B's poll (since=0) saw device A's layer+stroke at revision 2
OK: device B's poll at the current revision (2) got the small unchanged body
OK: device A's poll saw device B's own stroke too (both S1 and S2 on L1), revision 3
OK: an unseen mission key starts with one empty layer (no strokes), revision 0

All two-device probe assertions passed.
```

(Full probe script, for reproduction: starts a `RasterChartViewerServer` against the same synthetic
fixtures `tests/test_server.py`'s own `running_server` fixture uses, with a `state_dir` so
`mission_layers`/`sheets` routes are enabled, then issues real `POST .../ops` and `GET .../layers`
calls from two independent `urllib.request` clients against `127.0.0.1:<bound port>`. Not committed
— a throwaway verification script, not pipeline code or a kept test.)

## Acceptance Testing Plan

**Goal**: verify that two devices sharing one mission's `?mission=<key>` URL see each other's chart
layers, drawings, and HQ sheets, with the browser/UI side (not just the HTTP mechanism above).

**Prerequisites**
- [x] Type-checked and importable: `cd raster-chart-viewer && .venv/bin/mypy src` → success (above).
- [ ] Windows DCS machine reachable on the LAN, server restarted on this branch (after merge, `main`).

**Test cases / Edge cases / Pass criteria**: see the published card
(https://claude.ai/artifact/Mm2qBMz8DxyiPD6jwJr79H) and its source,
`docs/acceptance/2026-12-15-rc5-kneeboard-sync-card.md` — six test cases, two edge cases, one
"worth more than the rest" block (felt delay / silent loss), and a bring-back list. Not duplicated
here to avoid two copies drifting apart.

**Acceptance: PENDING (live).** This needs the Windows DCS machine and two real devices, neither
reachable from this development pass. Per root `CLAUDE.md`'s "Workflow" (DoD PASSED is the merge
trigger, live acceptance does not gate it) and the explicit dispatch note for this pass, this does
not block the merge. Tagged `#needs-flight` on `raster-chart-viewer/ROADMAP/RC-5.md`.

## Knowledge harvest

`/notes-harvest kneeboard-sync` surfaced 11 candidates from `implementation.md`'s "Notable
Discoveries" section, none flagged as a textual duplicate of an existing `notes/` bullet. Most are
either already captured as agent-memory (the mypy `Any | None` narrowing trick, the id-reuse-after-
delete convention — both already have their own `implementer`-memory files, so not re-added to
`notes/`) or process notes with no standalone value (the accidental-commit-attribution note, the
confirmed-no-untracked-module-touched check). Two were genuinely new and non-obvious, both added to
`notes/wire-protocol-validation.md`:

1. **A client-side FIFO send queue is enough to guarantee arrival order at the server with no
   wire-level sequence id — but only because the server applies each batch synchronously before
   responding.** Generalizes past this feature: the same pattern will be available to `[[MI-10]]`'s
   own brief/nav-edit sync.
2. **An op vocabulary that mixes "create" (reject on id collision) and "mutate/delete" (match-by-id,
   no version check) gives silently different last-writer-wins behaviour per op kind** — a plan's
   own risk-register prose describing this as one uniform behaviour was wrong and had to be
   corrected against the actual handler code. Also directly relevant to `[[MI-10]]`'s design.

## Recurring-fix pattern surfaced (process signal, not code debt)

Required Fix 2 (zero test coverage for `onMissionSnapshot`'s two named amendment rules, both
correctly coded) is the **7th occurrence** of this project's "a branch/condition that reads as
tested but isn't, caught at Reviewer, never reaching DoD live" pattern — now four distinct
sub-shapes (leaf/wiring-gap, sibling-gate masking, new-case-into-existing-gate, and this one:
a function implementing N named rules with zero test naming any of them specifically). Updated
`.claude/agent-memory/dod/project_untested_wiring_pattern_caught_at_reviewer_not_dod.md` with this
occurrence. The sequence is still working as designed (caught at Reviewer, not DoD) — but seven
occurrences of the same outer shape continues to argue for a mechanical check at
Architect/Implementer time ("for a function implementing more than one named rule, does the test
list name each rule") rather than relying on each Reviewer's own diligence catching it fresh every
time. Flagging as a process signal per this role's standing instruction, not as a defect in this
feature.

## Milestone completion question

Does RC-5's completion (Stages 1-4) change what the next milestone should be, or invalidate a
downstream assumption? **No, but it unblocks one.** `[[MI-10]]` (mission-interpreter's brief-page
side) depends on nothing RC-5 built changing — it was always going to consume the same
`?mission=<key>` convention and the same server-side pattern this pass used. What *does* change:
`[[MI-10]]`'s own implementer, once resumed, now has a working, tested reference implementation of
exactly the sync pattern it needs (the two notes-harvest entries above exist specifically so that
implementer does not have to re-derive the id-collision asymmetry or the ordering guarantee from
scratch).
