# DoD check: `fix/rc2-multitouch-dot` — two-finger drawing dot, then flick-pans-while-drawing

Video game add-on context: this is a fix in the raster chart viewer's browser drawing layer, a
client-side overlay drawn over DCS World's own RasterCharts. Nothing here touches real hardware.

**Verdict scoped to tip `a52d3ca46061331e1abb6388839589dbc73f9915`.** First action: `git rev-parse
HEAD` at dispatch was `e39f51828f35ab9b3a88a0b4d7c0556f96b481b3` (`main`), a strict ancestor of the
expected tip with a clean tree, so `git merge --ff-only a52d3ca4...` was run as instructed —
fast-forward, no conflicts. If the branch moves again, this verdict no longer applies.

## Code Quality

Subprojects touched, derived from the diff (`git diff --name-only e39f5182..HEAD`), not from
memory: only `raster-chart-viewer` carries `src`/`static`/`tests` changes
(`static/drawing.js`, `tests/js/drawing.test.mjs`). Everything else touched is docs/plans/roadmap/
agent-memory, not subproject code. Cross-checked against `.claude/scripts/subprojects.sh --code`'s
full list (`aircraft-layer audio-adapter body-layer brain-layer launcher mission-interpreter
raster-chart-viewer world-model`) — no other subproject's files appear in the diff.

Checks run from `raster-chart-viewer/`, using the **main checkout's** venv
(`/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv`) against this worktree's source, since a
worktree carries no venv of its own:

- `python -m ruff format --check src tests` — **19 files already formatted.**
- `python -m ruff check src tests` — **All checks passed.**
- `python -m mypy src` — **Success: no issues found in 9 source files.**
- `python -m pytest tests -q` — **55 passed.** This subproject has no `slow`-marked test (checked:
  the only hit for the string "slow" in `tests/` is a prose comment in `test_discovery.py`, not a
  pytest marker), so the plain run above already is the full suite `--full` would run; there is
  nothing additional `fast-tests.sh --full raster-chart-viewer` would exercise. **Tested tree sha:
  `a52d3ca46061331e1abb6388839589dbc73f9915`.**
- `node --check static/drawing.js` — **OK.**
- `node --test tests/js/*.test.mjs` — **25/25 passed** (23 pre-existing + 2 `cancelStroke` cases
  from the first fix commit; the `17ee2006` re-review round and the `070c6dd4`/`17ee2006` comment
  and `dblClickToZoom` fixes added no new pure-core behaviour, so the count is unchanged from the
  Reviewer's own re-review).

All four counts match what `review-multitouch-fix.md` and `security-review-multitouch-fix.md`
already report — re-run independently here, not taken on their word.

**No unhandled errors/panics, no debug output, no leftover TODO.** `git diff e39f5182..HEAD --
raster-chart-viewer/static/drawing.js | grep -nE '^\+.*(console\.|debugger|TODO|FIXME|XXX)'` —
no match.

## Scope & Correctness

- Matches the acceptance feedback exactly: both user reports in
  `docs/acceptance/2026-12-08-rc2-drawing-feedback.md` ("two finger tap ... leaves a drawing dot"
  and "drawing a long line also pans the map") are the two things this branch's two commits fix,
  and nothing else changed in `drawing.js` beyond the comment-reorder and `dblClickToZoom` fixes
  the Reviewer required.
- **No unplanned scope.** `security-review-multitouch-fix.md`'s "Scope read" confirms the diff is
  exactly `drawing.js` (+ its test file + docs/roadmap/agent-memory) — no new dependency, no new
  HTTP route, no Python file touched.
- **No new accepted plan decision.** This is a bug fix to the existing plan's U2 (draw mode must
  not also pan/zoom), not a new `U<n>`. Confirmed: no `U[0-9]` token appears in
  `review-multitouch-fix.md` or `security-review-multitouch-fix.md`; the one hit in the acceptance
  doc is a backward reference to the original U2, not a new decision.
- **No invariant violated.** "Sane values, always" is not implicated — this is DOM/gesture
  arbitration, not a value emitted to the aircraft or Petrovich. No DCS-authoritative-state,
  provenance, or read-only-install invariant is touched (this subproject has no Petrovich/DCS-write
  path at all, per its own `CLAUDE.md`).
- **All files staged.** `git status --porcelain` was empty before this report's own edits; the only
  files this DoD pass itself adds are agent-memory and this report (listed below), all staged with
  the final commit.

## Testing

- Core logic covered: `cancelStroke` (the new pure function) has two dedicated `node --test` cases
  (remove-by-identity leaving others; no-op on a stroke not present), re-verified running above.
  Both are meaningful — they exercise object-identity removal and the false/no-op branch, not
  decorative assertions.
- The DOM/OpenSeadragon gesture wiring itself (native pointer listeners, `DRAW_MODE_OFF` sweep) has
  no automated test, consistent with `raster-chart-viewer/CLAUDE.md`'s own stated, pre-existing
  exception ("`drawing.js`'s DOM/OpenSeadragon wiring is still manual-only") — not a gap introduced
  by this fix, and the manual case was exactly what the user's own live check already exercised.
- **No existing test broken** — 55/55 Python, 25/25 JS, same counts the Reviewer's two passes
  already recorded.

## Documentation

- **Reviewer findings addressed.** `review-multitouch-fix.md`'s two required fixes
  (`dblClickToZoom` added to `DRAW_MODE_OFF`; the misattached `undoStroke`/`cancelStroke` comment
  reordered) were both re-reviewed and confirmed FIXED in the `17ee2006` re-review round, verdict
  **APPROVED**. The one optional refinement (record the second flight-feedback item on `RC-2.md`)
  was also taken, confirmed in the same re-review.
- **Accepted-items ledger.** `.claude/scripts/accepted-items-ledger.sh plans/rc2-chart-drawing`
  produces no output on stdout or stderr at all (exit 0) — the plan's one and only decisions
  section is headed `## User decisions (2026-12-08)`, not the literal string
  `Decisions Requiring User Input` the script's `awk` anchors on, so the script's own
  "section not found" branch returns silently with nothing printed (the only one of its silent
  branches that prints nothing — the "no U<n> ids" and "not yet answered" branches at least leave
  a line on stderr). Verified by hand instead: `U1`–`U5` are each named and built in
  `implementation.md`, already flagged and hand-checked at the *original* DoD pass
  (`dod-check.md`, tip `62cc2373`); this fix round introduces no new `U<n>`. **This is the fourth
  distinct shape of a known ledger false-negative category** (three prior shapes already on
  record in Reviewer's and DoD's own agent-memory) — written up as a new DoD memory, below, since
  four independent occurrences is a process signal, not a one-off.
- **Non-obvious behaviour explained.** The OpenSeadragon 4.1.1 internals this fix depends on
  (capture-phase DOM-containment ordering being structural, not timing luck; the
  `pressHandler`/`nonPrimaryPressHandler` split meaning only the *first* finger's press reaches
  `canvas-press`; flick firing independently on `canvas-drag-end`; `canvas-double-click` being
  ungated by `preventDefaultAction`; the per-pointer-type `DEFAULT_SETTINGS` values) are explained
  in `review-multitouch-fix.md`'s own account, each re-derived by the Reviewer against the vendored
  source rather than taken on trust. I have additionally folded the two corrections this fix round
  proved — that drag-gating does not cover press, and that flick/`dblClickToZoom` need their own
  `gestureSettings` guard — into the pre-existing implementer reference memory for this exact file
  (`.claude/agent-memory/implementer/reference_openseadragon_canvas_drag_events_and_pointer_gating.md`),
  since that memory's original text read as "pointer-counting is never needed," which this bug
  disproved for the press (not drag) path. No separate `notes/` entry — the content is
  library-version-specific implementation detail, not a cross-cutting lesson, and the existing
  memory file is exactly where the next implementer touching this code will look.

## Security

`plans/rc2-chart-drawing/security-review-multitouch-fix.md` — **APPROVED**, no required fixes.
Confirmed read: every changed line stays inside the existing trust boundary (already-trusted
page script, already-vendored OpenSeadragon public API), no new dependency, no new LAN-facing
surface, `pointerId`/`isPrimary`/`pointerType` are browser-assigned and gated to
`pointerType === "touch"` with a per-gesture reset, so no growth/spoofing path. Matches this
subproject's standing threat model (single-user, LAN-only; a LAN peer is not a threat).

## Roadmap consistency

- `raster-chart-viewer/ROADMAP/RC-2.md`: `#status/done`, "Accepted and closed 2026-12-08 by the
  user," "Live acceptance: PASSED 2026-12-08" — the stale "PENDING (live)" paragraph the Reviewer
  flagged as a pre-existing (not-this-round) observation was already retired by `c49a72fc`, on this
  branch, before this DoD pass started. No `#needs-flight` tag remains live on the entry (the two
  remaining occurrences of the string are historical prose, not an open tag).
- `raster-chart-viewer/ROADMAP/raster-chart-viewer-roadmap.md` (the index): RC-2 listed **DONE
  2026-12-08**, RC-3 listed with no DONE marker (next). Consistent.
- Root `ROADMAP.md`'s Raster Chart Viewer row: "RC-2 freehand drawing (2026-12-08)" ·
  "Next: RC-3 measuring (32m tier); 4 backlog items" — consistent with both of the above. No edit
  needed from this pass; the row was already updated when the fix round's `070c6dd4` commit touched
  it.

## Milestone-completion question

Does this fix change what RC-3 (distance/bearing, next milestone) should be, or invalidate an
RC-3 assumption? **Yes, one line's worth:** RC-3 will add its own interactive mode on the same
OpenSeadragon viewer (placing/dragging measurement points), and this fix round's two mechanisms —
cancelling a touch-started gesture once a second finger lands, and the per-pointer-type
`gestureSettings` sweep that must be kept off (`clickToZoom`, `dblClickToZoom`, `flickEnabled`)
while any custom input mode owns the canvas — will very likely need to generalize to RC-3's
measuring mode rather than being redone from scratch. Not a blocker, not a scope change to RC-3
today; worth Architect reading `review-multitouch-fix.md` before cutting the RC-3 plan.

## Unblock-condition check

No outstanding `#needs-flight` tag, deferred item, or stated "fix it when X" exists on this branch
to execute — RC-2's live acceptance is PASSED, not pending, and this fix round carried no accepted
decision deferred to a later stage. Nothing to run here.

## Verdict

**PASSED.**

## Acceptance boundary — what this pass's fixtures structurally cannot reach

This DoD pass re-ran mechanical checks and re-read two already-APPROVED review/security reports; it
did not touch a tablet. **The live acceptance for this exact fix is not pending, because it already
happened**: the user tested on the tablet at `070c6dd4` (which carries both fixes from this branch)
and said *"RC-2 PASS"*, before this fix's own re-review/security rounds ran. What that live test
could not have covered, and nothing here closes: the `17ee2006` re-review round's two changes
(the `dblClickToZoom` fix and the comment reorder) landed **after** that tablet session — the
`dblClickToZoon` double-tap-zoom fix specifically has never been touched by a human finger. It is
small (one array entry, already unit-verified by the mechanism it reuses) and the security/Reviewer
passes both independently confirmed it against the vendored source, but "a double-tap in draw mode
on a tablet no longer zooms" is, strictly, unverified by a live finger. Per this project's acceptance
rule, that does not block merge — flagging it rather than asking the user to test it again right now.
No new test card: the user already passed this feature live, and the one unverified increment is
too small to warrant a second sortie by itself. If the user does another drawing session on `main`,
a double-tap check would close this one remaining gap.

## Knowledge harvest

- `/notes-harvest rc2-chart-drawing` run: four candidates surfaced, all from the *original*
  feature's `implementation.md`/`review.md` (venv-setup detail; `node --test` directory-vs-glob
  discovery, already stated verbatim in `raster-chart-viewer/CLAUDE.md`'s own Commands section;
  "no deviation from plan shape"; the already-fixed test-header required fix). None cleared the
  bar — each is either obvious/ephemeral, already in `CLAUDE.md`, or a process confirmation, not
  an earned insight. Nothing added to `notes/`.
- This fix round's own documents (`review-multitouch-fix.md`,
  `security-review-multitouch-fix.md`) hold real non-obvious insight (OpenSeadragon 4.1.1's
  drag-vs-press gating gap, flick-on-drag-end, ungated double-click) — folded into the existing
  implementer reference memory for this file (see "Documentation" above) rather than `notes/`,
  since it is single-library implementation detail, not a cross-cutting lesson, and that memory is
  exactly where a future implementer on this file will look.
- **Recurring-fix pattern surfaced, process signal for the user:** the accepted-items ledger script
  has now silently missed a plan's decisions section four separate times, across both Reviewer and
  DoD, in four different ways (indented `**Answered` line; first-of-several same-named heading; a
  later revision's renamed heading; here, a plan that never used the canonical heading phrase at
  all — and this last shape prints nothing at all, unlike its siblings). New DoD memory:
  `.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_non_canonical_heading_phrase.md`.
  Four independent occurrences is enough that this is process debt, not code debt — worth fixing
  the script to match on structure (an `**Answered` line followed by `**U<n>` items) rather than
  exact heading text, or having Architect standardize on one heading string project-wide, rather
  than continuing to catch it by hand at Reviewer/DoD on every new plan.

## Checks run (summary)

| Check | Result |
|---|---|
| `ruff format --check` | 19 files already formatted |
| `ruff check` | all checks passed |
| `mypy src` | no issues, 9 files |
| `pytest tests -q` | 55 passed |
| `node --check static/drawing.js` | OK |
| `node --test tests/js/*.test.mjs` | 25/25 passed |
| Debug-output/TODO grep on the diff | no match |
| Accepted-items ledger | no mechanical output (heading mismatch, 4th known shape); hand-verified U1–U5 built |
| Roadmap consistency (entry, index, root table) | consistent |
