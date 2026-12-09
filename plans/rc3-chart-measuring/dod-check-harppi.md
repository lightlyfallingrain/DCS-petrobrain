# Definition of Done: RC-3 harppi stage (`feature/rc3-harppi`)

Video game add-on context: a measuring/drawing aid (ruler, harppi = drawing compass) on the DCS
World raster chart viewer — a browser page, single-user, LAN-only. Nothing here touches real
hardware.

**Verdict scope:** this verdict is about one commit, `d8509ed4` (branch tip at dispatch time),
checked out detached in this worktree. Base: `main` at `bba6596e`. If the branch has moved since,
this verdict is stale and must be re-run.

## What changed (`git diff bba6596e...d8509ed4`)

22 files, +3026/-109. No Python source touched (`git diff ... -- '*.py' 'src/'` empty — confirmed
directly, matching Reviewer's and Security's own findings). All real behaviour change is in
`raster-chart-viewer/static/*.js` + `tools-config.json` + `index.html`; the rest is plans,
agent-memory, and `raster-chart-viewer/CLAUDE.md` docs. 18 feature commits plus the review/
performance/security gate commits.

## Code Quality

- **Subprojects touched (derived from diff, not memory):** `raster-chart-viewer` only
  (`.claude/scripts/subprojects.sh --code` confirms this is the full set; no other subproject file
  appears in the diff).
- Full suite run against the checked-out tip `d8509ed4`, from this worktree (checkout succeeded
  cleanly — not the main-based-worktree trap, `.claude/agent-memory/dod/feedback_dod_worktree_pythonpath_trap_applies_here_too.md`):
  - `ruff format --check src tests` → 19 files already formatted. PASS.
  - `ruff check src tests` → All checks passed. PASS.
  - `cd raster-chart-viewer && mypy src` (strict, CWD-local config) → Success: no issues found in
    9 source files. PASS.
  - `PYTHONPATH=src pytest tests -q` (main checkout's `.venv`, absolute path — this worktree has no
    `.venv` of its own; `pytest-xdist` not installed in that venv, so run serial, not parallel —
    full suite, not a sample) → **55 passed**. PASS. (No Python changed this stage; this confirms
    no regression, same count as the prior ruler/snap stages.)
  - `node --test tests/js/*.test.mjs` (glob form, per subproject CLAUDE.md) → **203/203 pass**
    (up from 119 at the snap stage — 84 new: `harppi.test.mjs`, `config-comments.test.mjs`, plus
    `ruler.test.mjs` additions for U28/U30/U31). PASS.
  - `node --check` on every touched `static/*.js` file and the page's inline script: clean
    (re-confirmed; also run by Reviewer).
- **Tested tree sha:** `d8509ed4`. A merge whose tree matches this sha may skip its own full run.
- No unhandled errors/panics in data paths: every new numeric parse (`harppiSpecFromConfig`,
  `rulerDimensionsPx`, the geometry helpers) is `isFiniteNumber`-gated with range bounds and a
  logged fallback, confirmed by Reviewer's trace and Security's row-by-row check — not re-derived
  from scratch here, spot-checked against `harppi.js` L160-408 and L505-567.
- No debug output: `grep -nE '\b(TODO|FIXME|console\.log|debugger;)\b'` over the added lines of
  every touched `static/*.js` file → no hits.
- No leftover TODO comments introduced by this feature.

## Scope & Correctness

- Implementation matches `plans/rc3-chart-measuring/harppi-spec.md` (H1-H16) and `plan.md`
  (U28-U32) — traced commit-by-commit by Reviewer (`review-harppi.md`), spot-checked here against
  H9 (hinge sets spread along the needle-marker axis), H11 (ticks marker-side only, arc full
  width), H15/H16 (the two Shift-drag modes) and U30/U31 (ruler scale-corner pivot) by reading the
  code directly; matches.
- No unplanned scope added silently: `wheel-pan.js`/`wheel-pan.test.mjs` appear in the full test
  run (203 tests includes its ~30) but **not in this branch's own diff** — it is already on `main`
  from a separate, already-merged feature; not scope creep of this branch.
- No CLAUDE.md invariants violated: "sane values, always" — every new geometry function
  (`apexHalfAngleRad`, `hingeHeightPx`, `swingAngleDeg`, etc.) clamps its trig input to a valid
  domain and returns `null` rather than NaN/Infinity on a degenerate case (confirmed by Security's
  row-by-row table and spot-checked directly at `harppi.js` L160-408). No chart image or
  DCS-decoded data committed (`git diff --name-only ... | grep -iE '\.(png|jpg|jpeg|dds|zip)$'` →
  empty).
- All new files staged: branch tip has a clean working tree (`git status --porcelain` empty after
  checkout); every file in the diff is committed.

## Testing

- Core logic covered by tests: `harppi.js`'s pure core (geometry, hit zones, tick list, spec
  parsing) has a 504-line dedicated test file; `ruler.js`'s new U30/U31 geometry has property-based
  assertions (pivot corner provably unmoved, dragged point provably on the pivot-ray — confirmed
  by reading `ruler.test.mjs`, not just trusting Reviewer's account); `config-comments.js` has its
  own 43-line test file covering the comment-stripper's edge cases (markers inside strings,
  unterminated block).
- Tests are meaningful: the ruler geometry tests assert geometric invariants, not just "returns an
  object"; the config-comments tests include the adversarial cases (comment markers inside JSON
  string values).
- No existing tests broken: full suite is green (203/203 JS, 55/55 Python).
- **One known, narrow gap — stated as the acceptance boundary, not a blocker:** the required fix
  in `1ed3f9e1` (releasing Shift mid pen-end drag resumes drawing, `markerDrawWanted` vs.
  `markerDrawActive`) has **zero automated test coverage of the exact transition it fixes**, and
  this transition was not part of the user's original live test either — it is a defect the
  Reviewer found by reading the code, after the user's "approved. review, merge." This is also
  recorded in Reviewer's own memory
  (`.claude/agent-memory/reviewer/feedback_modifier_latched_flag_must_reset_on_release.md`). No
  fixture and no automated suite can tell us this interaction (tap Shift, release it while still
  holding the mouse button down, mid pen-end drag) behaves correctly now — only a human trying it
  in a browser can. This is exactly the class of gap this role's own worked example (F10 "Scan")
  describes: the fix is correct by inspection, but nothing here proves it experientially. Given the
  low stakes (a browser drawing tool, not an aircraft-control or belief path) and this project's
  batched-live-testing convention, this is **not worth gating the merge on** — it is named here so
  a future reader does not mistake the passing test suite for proof this interaction works, and it
  is folded into the harppi-stage roadmap entry below as a specific thing to try next time the user
  is in the browser testing RC-3 (alongside the compass rose and toolbox UI still to come).

## Documentation

- Reviewer findings addressed: both required fixes from `review-harppi.md` landed in `1ed3f9e1`
  (the Shift-release code fix; the `implementation.md` extension) — confirmed by reading the
  commit's diff directly, not just trusting the commit message. Both optional refinements
  (`chart-tools.js`'s `registerKind` contract comment gaining the `mods` argument;
  `config-comments.js`/its test file added to `raster-chart-viewer/CLAUDE.md`'s Structure/Testing
  sections) also landed, confirmed present in the current `raster-chart-viewer/CLAUDE.md`.
- Accepted-items ledger: `.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring`
  prints nothing — as Reviewer's own report notes, this plan's decisions live under scattered
  inline `**U<n>` bullets and `harppi-spec.md`'s own `H<n>` headings, not the one heading string
  the script matches. Read by hand instead:
  - **H1-H14, H16** — built, consistent with spec text (hinge-sets-spread H9, marker-side ticks
    H11, configurable bow ticks/labels H12-H14, needle-Shift-drag H16). Test: `harppi.test.mjs`.
  - **H15** — built; the one sub-case Reviewer flagged (Shift released mid-drag) is now fixed in
    `1ed3f9e1`, see Testing section above for its test-coverage gap.
  - **H3** (two-finger touch spread) — not built, deliberately: both `harppi-spec.md` and
    `harppi.js`'s own module comment say so; H15/H16/U31's touch variants are explicitly **TBD by
    the user**, an open design question (not a deferred commitment with a stated unblock
    condition) — nothing to execute here.
  - **U28** (configurable text/tool sizes) — built: `ruler.js` `width_km`/`label_size_km`,
    `harppi.js` `label_size_km`/`arm_length_km`/`bow_radius_km`. Test: config-driven cases in both
    `ruler.test.mjs` and `harppi.test.mjs`.
  - **U29** (config self-documents) — built: `tools-config.json` block comment,
    `config-comments.js`, wired into `index.html`. Test: `config-comments.test.mjs`.
  - **U30** (ruler pivots on scale-side corner) — built: `rotateAboutScaleCorner`. Test: property
    assertions in `ruler.test.mjs`.
  - **U31** (Shift+drag on ruler body rotates, live-switchable) — built: `shiftRotateStart`/
    `shiftRotate`. Test: `ruler.test.mjs`.
  - **U32** (Cmd-Z/Ctrl-Z undo) — built: `drawing.js` `onKeyDown`. Not separately unit-tested
    (same convention as the pre-existing Undo-button path it shares — `undoLastStroke` — which is
    itself covered by `drawing.test.mjs`'s existing undo assertions); low-risk, keyboard-dispatch
    only.
- Non-obvious behaviour explained: `harppi.js`'s own module docstring and
  `raster-chart-viewer/CLAUDE.md`'s Structure section both carry the full account (hinge-along-axis
  mapping, four hit zones, the two Shift-drag modes, why two-finger touch isn't built).

## Security

- `plans/rc3-chart-measuring/security-review-harppi.md` exists, **APPROVED**, no required fixes,
  nothing filed to backlog.

## Acceptance Testing

**Already live-tested and approved by the user**, before this DoD pass — not pending. Recorded in
`harppi-spec.md`, "Approval — user, 2026-12-09": *"approved. review, merge."*, naming the tested
commit explicitly: *"Live-tested by the user on `feature/rc3-harppi` at `c7024c6c` (harppi H1–H16,
ruler U28–U31, config documentation U29, Cmd-Z / Ctrl-Z undo U32). Touch gestures for H15/H16/U31
remain TBD."* This mirrors the snap stage's own precedent (`snap-spec.md`, "Live acceptance") —
no separate test card is needed; one would only restate what the user already did.

**What this approval does and does not cover:** it covers every behaviour in H1-H16/U28-U32 as
built at `c7024c6c`. It predates two things that happened after it: the review-fix commit
`1ed3f9e1` (code-level fix only, not re-tested live — see the Testing section's acceptance-boundary
note above) and the gate commits (performance/security, no behaviour change). **Acceptance
boundary, stated plainly:** a passing test suite and a clean review cannot show that releasing
Shift mid pen-end-drag now resumes drawing correctly in a real browser — only trying it can. That
one interaction, plus the still-TBD touch gestures for H15/H16/U31, are the concrete things worth
trying together next time the user is in the browser on RC-3 (batched with the compass rose and
toolbox UI still to come, per this project's batched-live-testing convention).

## Milestone-completion question

Does the harppi stage's completion change what the next milestone should be, or invalidate a
downstream assumption? **No.** RC-3's own plan already named the compass rose and toolbox UI as
the remaining work in an order not yet fixed; the harppi stage's shape (chart-anchored,
multi-instance, config-driven, Shift-drag free-adjust) reinforces rather than changes that plan —
the compass rose is expected to reuse the same `chart-tools.js` contract this stage generalised
(`handleDrag(zone, point, mods)`, `handleDragStart`/`handleDragEnd`), the same second-order effect
the ruler stage already predicted for harppi.

## Overall Verdict: **PASSED**

All mechanical checks green at `d8509ed4`; both Reviewer required fixes verified landed by reading
the diff directly; Performance (APPROVED, MONITOR) and Security (APPROVED) both signed off; user
live-acceptance already on file for the built behaviour. One narrow, low-stakes testing gap named
above as the acceptance boundary, not gating the merge.
