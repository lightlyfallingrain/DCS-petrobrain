# DoD: feature/mi-snail-grid -- PASSED

DCS World video game add-on (Petrobrain, Mi-24P); nothing here touches real hardware. All
coordinates/grids are in-game simulated map data.

**Scoped to tip `468196e962eaf54835c7244e6814b4a620b54e3e`**, verified a strict ancestor relation
from local `main` at `82d71459` and fast-forwarded this worktree onto it
(`git merge --ff-only 468196e9...`). This verdict covers exactly that commit; if the branch moves,
re-run.

No `plan.md` — this is a user-directed MI-9 follow-up done on the light path (small, additive
display/input switch on an already-shipped edit surface, not a new milestone). Scope confirmed
against `plans/mi-snail-grid/review.md` (APPROVED, no required fixes) and
`plans/mi-snail-grid/security.md` (APPROVED, no required fixes) — both already on the branch.

## Code Quality

**Touched subprojects, from the diff** (`git diff --name-only main...feature/mi-snail-grid`),
never from memory: `dcs-coords`, `mission-interpreter` (plus `body-layer/ROADMAP/*` text and
`.claude/agent-memory/security/*` — no code).

Neither subproject had a `.venv` in this worktree (worktrees don't carry one); ran each subproject's
own commands with the matching main-checkout venv's binaries, cwd inside this worktree's own
subproject directory (per `dcs-coords/CLAUDE.md`: "dcs-coords uses world-model's venv"; mypy's
config discovery is CWD-only either way).

**dcs-coords** (world-model's venv):
- `ruff format --check src tests` — 8 files already formatted.
- `ruff check src tests` — all checks passed.
- `cd dcs-coords && mypy src` — Success, 5 source files.
- `PYTHONPATH=src pytest tests -q` — 51 passed.

**mission-interpreter** (own venv, `pythonpath = ["src", "tests", "../dcs-coords/src"]` from
`pyproject.toml`, resolving to *this worktree's own* `dcs-coords` copy since it's CWD-relative):
- `ruff format --check src tests` — 85 files already formatted.
- `ruff check src tests` — all checks passed.
- `mypy src` — Success, 53 source files.
- **Full suite** (`pytest tests -q -n auto`, no `-m` filter): 461 passed, 5 skipped. Checked for
  any `slow`-marked test first (`pytest tests -q -m slow --collect-only` → "no tests collected,
  466 deselected") — mission-interpreter currently has none, so the fast set and the full set are
  identical here; this run is still the full run DoD owns, not a shortcut.

No unhandled errors/panics in data paths (security.md's own exception-surface trace confirms every
new conversion function raises only `ValueError`, never crashes). No debug output or TODO/FIXME
introduced by this diff:

```
git diff 82d71459..468196e9 -- dcs-coords mission-interpreter | grep -niE 'TODO|FIXME|print\(|console\.log|debugger'
```
→ no matches.

## Scope & Correctness

- No `plan.md` to diff against; implementation matches the user's own quoted words (BL-17.md's
  2026-12-11 note, BL-B155.md) as traced in `review.md` and confirmed by reading the shipped code
  (spiral layout, short/full-form parsing, context-from-previous-row rule, depth-kept-as-typed).
- No unplanned scope added — review.md traces the whole chain (library → MI coords wrapper →
  input parser → service → UI) against exactly the quoted spec, nothing extra.
- No CLAUDE.md invariants violated: coordinate math stays in `dcs_coords` (root `CLAUDE.md`
  Subprojects; `mission-interpreter/CLAUDE.md`'s "Coordinate math" note), no new dependency, no
  DCS-authoritative-data override, no raw hardware/weapon claim (this is in-game location text).
  "Sane values, always" — depth is bounded 1–10 and checked (`_check_depth`) before any digit list
  is used; a malformed/out-of-range reference is refused, never guessed.
- All files are already committed on the merged branch — `git status --porcelain` was clean before
  this DoD pass began (see below for what this pass itself added).

## Testing

- Core logic covered: `test_snail.py` (14-case-listed, review.md confirms read not just run: the
  user's own worked example verbatim, spiral-layout trace against the ASCII diagram, malformed-
  reference/depth-bound/far-edge-clamp cases), `test_nav_edit_snail_input.py` (accepted/refused
  forms, context-required case), `test_service_nav_edit.py` (snail-row resolution: depth kept as
  typed, MGRS at cell centre, bearing/distance still computed; refusal cases),
  `test_schema_pilot_brief_page.py` (read-only-row snail derivation from a stored MGRS).
- Tests are meaningful: both review.md and security.md independently re-ran them (review.md from
  inside each subproject; security.md from an isolated snapshot since the branch was checked out
  elsewhere) and read the assertions, not just the pass count.
- No existing tests broken: full suites above are green; mission-interpreter's 461/5 skipped
  matches the pre-existing skip count noted in review.md (real-sample/live-Ollama guards,
  unrelated).

## Documentation

- **Reviewer findings**: `review.md` verdict APPROVED, Required Fixes: None. One Optional
  Refinement (list `snail.py` in `dcs-coords/CLAUDE.md`'s Structure section) — checked:
  `dcs-coords/CLAUDE.md` already lists `snail.py` under Structure (added by the review-note commit
  `e737c932`), so this is already done.
- **Accepted-items ledger**: `.claude/scripts/accepted-items-ledger.sh plans/mi-snail-grid` prints
  nothing — no `U<n>` plan decisions exist for this feature (no `plan.md`), consistent with
  review.md's own note that it reviewed against the user's words directly.
- **Non-obvious behaviour**: documented in `dcs-coords/src/dcs_coords/snail.py`'s own docstrings,
  `dcs-coords/CLAUDE.md`'s Structure entry, `mission-interpreter/src/nav_edit/snail_input.py`'s
  module docstring (context rule, depth tolerance), and now `body-layer/ROADMAP/BL-17.md` /
  `BL-B155.md` for where the spoken form is headed. This DoD pass added a matching follow-up entry
  to `mission-interpreter/ROADMAP/MI-9.md` (see "Roadmap" below) — the feature previously had no
  MI-9-side record at all, only BL-B155's forward pointer to it.

## Security

`plans/mi-snail-grid/security.md` exists, verdict APPROVED, Required Fixes: None. Deep analysis
covered the new regex surface (ReDoS — not vulnerable, bounded by `_check_depth`/an explicit
`{0,9}` cap), the exception surface (`ValueError` only, no latent `KeyError`), the wire-facing
string field (same shape as existing `mgrs`/`place_name` fields, same request-size/row-count caps
already in place from `[[MI-B9]]`), and the rendering path (`textContent` only, no `innerHTML`
injection). Independently re-ran the test suites from an isolated snapshot.

## Roadmap and acceptance card

- **`mission-interpreter/ROADMAP/MI-9.md`** — added a "Follow-up — the MGRS \| Snail switch"
  subsection under Stage 1 (not a new milestone), with what was built, the inspect-and-adapt
  answer, the DoD checks, and the acceptance boundary / `#needs-flight` pointer.
- **Root `ROADMAP.md`** — Mission Interpreter row updated (Phase text, "Last milestone done" column,
  "Next" column's `#needs-flight` list) to reflect this follow-up, in the fixed one-line shape.
- **`docs/acceptance/2026-12-10-mi9-nav-edit-card.md`** — folded the MGRS \| Snail switch in: a new
  "Folded in 2026-12-11" paragraph under "What this checks", a restart-note addition, three new
  Test Cases (12–14, read against the actual shipped JS in `static/index.html` and the actual
  `snail_input.py` regex — not guessed), an updated Pass Criteria count, and a new Known Gap line
  (spoken form not built). **Republished to the same card URL**
  (https://claude.ai/artifact/MdtyaFM8Br6928ja38AuLe, version 2) rather than creating a second
  card, so the one link the user already has stays current.
- **Inspect-and-adapt** (this follow-up's own completion): does not change what MI-9 Stage 2 should
  be — it's a format on the same resolved position Stage 1 already built, not a new data path.
  It does feed `[[BL-17]]`'s Set Mark stage, already noted on `BL-17.md` and `BL-B155.md`.

## Acceptance boundary

Every check above exercises the server-side math (`dcs_coords.snail`, the input parser, the
`nav-recompute` resolve path) and the Reviewer/Security re-reads of the actual rendering code
(`textContent`-only, the toggle's `localStorage` key). **None of it can exercise a real browser**:
clicking the MGRS | Snail toggle, typing a short snail reference into a live input and watching
the debounced recompute fire, or confirming the short form actually reads comfortably on a
kneeboard. That is exactly what Test Cases 12-14 on the folded-in card exist for.

## Acceptance testing: PENDING (live)

The user restarts mission-interpreter from `main` and exercises the MGRS | Snail switch plus a
typed snail waypoint on the brief page. **`#needs-flight`**, folded into the existing MI-9 nav-edit
card rather than a new one — no live acceptance wait blocks this merge (user direction, 2026-10-26).

Card: `docs/acceptance/2026-12-10-mi9-nav-edit-card.md`, published
https://claude.ai/artifact/MdtyaFM8Br6928ja38AuLe, **branch `main`**.

## Unblock condition check

This feature carries no deferred debt with a stated clearing command beyond the live flight itself
(which genuinely needs a browser/DCS session and cannot be run from here, hence PENDING (live) —
labelled, not guessed). `[[BL-B155]]` (the spoken form) is filed as open, later-stage backlog with
no unblock condition yet to run — it is scoped for its own future plan, not a condition this
feature deferred.

## Knowledge harvest

`/notes-harvest mi-snail-grid` returned no candidates — no `implementation.md`/`debug.md` exist
(light path, no plan), and `review.md`'s Required Fixes section is empty. Nothing added to
`notes/`.

No required fixes on this branch (Reviewer or Security) to check against prior recurring-fix
categories — nothing to search for a pattern.

## Verdict

**PASSED** at tip `468196e962eaf54835c7244e6814b4a620b54e3e`. Fast-forwarded into this worktree's
`main` (now at the same sha). Ready for the main loop's `/merge`.
