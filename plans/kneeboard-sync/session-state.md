# MI-10 (kneeboard sync, brief-page side) — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume MI-10`)

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

Branch: `feature/mi10-kneeboard-sync` · worktree `../DCS-petrobrain-mi10-kneeboard-sync` · tip: see
`git log -1` (this file's own commit) · base `main` at `4a2b541d`

Scope: `plans/kneeboard-sync/plan.md` **Stage 5** (MI side) and **Stage 6** (two-device manual
acceptance, needs the user). Stages 1-4 (RC-5, chart viewer) are merged on `main`; their reports in
this directory (`implementation.md`, `review.md`, `performance-review.md`, `security-review.md`,
`dod.md`) are RC-5's and stay as they are. MI-10's reports get `mi10-` prefixed names
(`mi10-implementation.md`, `mi10-review.md`, `mi10-performance.md`, `mi10-security.md`,
`mi10-dod-check.md`) so they do not overwrite RC-5's.

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done (U3 = a) | plan.md "Amendment, Architect re-check for Stage 5"; Goal/Plan Aligner skipped (no Petrovich behaviour, explore-notes "Workflow") |
| 2 Implement + review | done — APPROVED WITH MINOR FIXES (applied), self-review | mi10-implementation.md, mi10-review.md |
| 3 Perf + security | done except one user choice — perf APPROVED MONITOR; security APPROVED, low-risk key-gating finding awaits A-D; MI-B11 filed | mi10-performance.md, mi10-security.md |
| 4 DoD + merge | not started | mi10-dod-check.md |

## Next action
User picks A/B/C/D for the security finding "edit writes accepted for any well-formed key"
(`mi10-security.md`, recommended C). If C: Implementer adds `store.has_route(key)` check to
`_handle_write_edits` (404) + test, then Reviewer of the fix, then re-check security; record in
`mi10-implementation.md`/`mi10-review.md`/`mi10-security.md`. If A/B: record (B → mint `MI-B`
item). Then Segment 4: DoD → `mi10-dod-check.md`, full suite, roadmap MI-10 + RC-5 Stage 6
`#needs-flight`, test card naming `main`, delete this file, `/merge`.

## User decisions this session
- 2026-12-15: run MI-10 under `/non-agentic-workflow` with `plans/kneeboard-sync/plan.md`.
- 2026-12-15: U3 = (a), brief edits per section: *"U3 - a, continue"*.
- (earlier, in plan.md) U1 per mission not per run; U2 malformed `?mission=` → standalone.

## Open questions for the user
- Security low-risk finding, A/B/C/D (`mi10-security.md`); recommended C.

## Things a resuming session would otherwise get wrong
- The plan's Stage 5 text still says `?run_id=` and "404 when empty": both superseded (U1 amendment;
  A2). Read the amendments before the Stage 5 text.
- RC's reference implementation of the same sync pattern (poll with `?since=`, FIFO send queue,
  hold snapshot while editing) is on `main` in `raster-chart-viewer/static/drawing.js`
  (`pollMission`, `onMissionSnapshot`) and `mission_layers.py`; reuse its shapes.
- `.claude/worktrees/agent-a79ab754efe400bf5` is a leftover, unregistered directory (not in
  `git worktree list`); probably the stopped MI-10 implementer's. Holds no work. Not touched.
- `raster-chart-viewer` has no venv in the main checkout; Stage 5 touches only `mission-interpreter`.
- The page wiring has never run in a real browser (no DOM harness in MI). The Stage 6 card must
  name: edit different brief sections on two devices; open Edit on one while the other edits, then
  Done with no change (must not overwrite); Reset on one shows on the other; map tab opens the
  mission's layers.
- Old MI-9 `localStorage` edits are deliberately not migrated (mi10-implementation.md).
- `accepted-items-ledger.sh` cannot read this plan's "settled" wording; read U1-U3 by hand.
