# Definition of Done: refactor/dcs-coords

DCS World video game add-on (Petrobrain, Mi-24P); nothing here touches real hardware. All MGRS/DCS
coordinates below are in-game simulated data.

**Verdict scoped to tip `2259f527e0e30e6a04012348884fd3ed88d8f88c`**, fast-forward-merged onto
local `main` (was `1acf787629e911af89990bd7ad19d30e0c28568f`) in this DoD worktree. HEAD was a
strict ancestor of the tip and the tree was clean, so `git merge --ff-only 2259f527...` ran as
instructed — no snapshot/`git archive` fallback was needed.

## Inputs

- `plans/dcs-coords-refactor/review.md` — APPROVED, no required fixes.
- `plans/dcs-coords-refactor/security.md` — APPROVED, no required fixes.
- User reconfirmed D1 "c" (dropping MI-9's U2 region-bounds refusal) on 2026-12-11, verbatim: *"I
  will notice a waypoint with course and distance way off what I expect. Keep as is."*
- No `plan.md`: user-directed refactor, scope recorded in `review.md`.

## Code Quality — full suite, each touched subproject

No venv exists in this worktree for any subproject (gitignored, not shared). Ran each
subproject's own venv binaries from the main checkout (`/Users/sg/Code/DCS-petrobrain/<sub>/.venv/
bin/...`), `cwd` set inside this worktree's own subproject directory for config discovery.
`dcs-coords` has no venv of its own — ran it with `world-model`'s (has `pyproj`/`ruff`/`mypy`/
`pytest`), per the dispatching instructions.

| Subproject | format | lint | mypy --strict | full tests |
|---|---|---|---|---|
| `dcs-coords` | clean (8 files) | clean | clean (4 files) | 37 passed |
| `world-model` | 7 files pre-existing debt (below) | 24 pre-existing findings (below) | clean | 623 passed, 3 skipped |
| `body-layer` | 2 files pre-existing debt (below) | clean | clean (102 files) | 4056 passed, 4 xfailed |
| `mission-interpreter` | clean (117 files) | clean | clean (52 files) | 441 passed, 5 skipped |

Parallel (`pytest-xdist -n auto`) where available (all four).

**Pre-existing format/lint debt verified not introduced by this branch** (diffed each flagged file
against its content at the pre-merge `main` tip `1acf7876`):

- `world-model`'s 7 unformatted files: six `research/*.md` files (code fences ruff also formats)
  untouched by this branch, plus `tools/validate_m7_stage3.py` — this branch added exactly one
  `sys.path.insert` line to it; running `ruff format --check` on the file's pre-branch content
  (extracted via `git show 1acf7876:...`) already fails the same way.
- `world-model`'s 24 lint findings: 21 are `EXE001`/`C408`/`B023` in files this branch never
  touches. The 2 touched files (`derive_afghanistan_full_region.py`,
  `report_control_point_errors.py`) only changed an import path (`coordinates` → `dcs_coords`)
  and a doc comment; `report_control_point_errors.py`'s single `I001` finding reproduces
  identically against its pre-branch content (shifted one line by the inserted import).
- `body-layer`'s 2 unformatted files are `research/*.md`, untouched by this branch's diff.

None of this debt is new; none of it is this branch's to fix.

**Debug output / TODO / FIXME**: none introduced — `grep` over the full branch diff (`dcs-coords`,
`world-model`, `body-layer`, `mission-interpreter`) for `TODO|FIXME|XXX|pdb.set_trace|breakpoint()`
and added `print(` calls returns nothing.

**Unhandled errors in data paths**: security.md traced every exception path on the new/changed
code (MGRS parsing, `nav-recompute`, `mgrs_to_position`) and confirmed `ValueError` is the only
type raised anywhere in `dcs_coords`, fully caught at every call site. Not re-verified line-by-line
here beyond spot-checking `coords/__init__.py` and `nav_edit.py`'s catch — consistent with
security.md's finding.

## Scope & Correctness

- Matches `review.md`'s recorded scope: cherry-picked `hq-chart-layers` Stage 1 (shared
  `dcs-coords` library, world-model + body-layer migrated) plus MI's own migration off
  world-model's coordinate math onto `dcs_coords` in-process, with `pyproj` added as an explicit
  MI dependency (third declarer of an existing project-wide pin, not a new package — security.md's
  Dependency Status section).
- No invariants violated. "Sane values, always" was specifically checked by both Reviewer and
  Security against D1 "c": dropping the region-bounds refusal was confirmed to stay a
  display-quality gap (a finite, wrong-but-plausible course/distance), never a NaN/Inf or crash
  path — `pyproj`'s Transverse Mercator projection verified finite arbitrarily far from the
  central meridian, including at a simulated 500,000 km worst-case chained-waypoint drift.
- Module independence: `mission-interpreter` is now a third documented in-process `dcs_coords`
  consumer alongside `world-model`/`body-layer`, justification stated in both `dcs-coords/
  CLAUDE.md` and root `CLAUDE.md`'s "Module independence" section.
- `git status --porcelain` clean before my own edits; all new files from the branch were already
  staged/committed by the time this DoD check ran (fast-forward merge, nothing to stage).

## Testing

- Core logic covered: `dcs-coords`'s `wgs84_to_mgrs` tests pinned against independently-known
  references (not circular); `mgrs_to_wgs84`'s own tests are round-trips (self-consistency, flagged
  as such in review.md, not re-opened). Real control-point tests retained in `world-model`.
- No existing tests broken — all four full suites pass at their expected/prior counts.

## Documentation

- Reviewer findings: **none required.** Three optional refinements noted (server.py docstring,
  `fast-tests.sh` `PP`-mapping comment, dead test stub) — left as-is per Reviewer's own framing
  ("fine to leave or prune"); not required fixes, not blocking.
- `.claude/scripts/accepted-items-ledger.sh plans/dcs-coords-refactor` printed nothing — this
  feature has no `plan.md` (by design, a user-directed refactor; scope lives in `review.md`), so
  there is no `**U<n>**` ledger for it. The one accepted-decision reference that *does* carry a
  `U<n>` id belongs to a different feature (MI-9's own `plan.md`, U2) and is accounted for below.
  - **U2 (MI-9's 20 km region-bounds refusal)** — dropped by this branch, by explicit user decision
    D1 "c", reconfirmed 2026-12-11. Recorded on its owning entry file,
    `mission-interpreter/ROADMAP/MI-9.md` Stage 1, with the consequence spelled out (no
    region-bounds refusal in MI's in-process path; world-model's own `/mgrs_to_position` endpoint
    is unaffected and still refuses).
- Non-obvious behaviour: MGRS centre-vs-corner convention change and pyproj's finite-anywhere
  behaviour harvested into `notes/coordinate-transforms-and-projections.md` (see Knowledge
  Harvest below) — both are the kind of thing a future reader would otherwise have to re-derive.

## Security

`plans/dcs-coords-refactor/security.md` — APPROVED, no required fixes. Mode 2 deep analysis, after
Reviewer. Dependency (`pyproj` in MI) checked against CVE-2023-4863 (fixed well below the installed
3.7.2) — not reachable. No new listener, no new deserialization path, no shell-out.

## Recurring-fix check (step 4)

Both `review.md` and `security.md` report **no required fixes** on this branch, so there is no fix
category to check against prior recurring-fix memories. Searched anyway
(`memory-search.py coordinate mgrs centre corner`, `region bounds refusal dropped`): one prior hit
(`reviewer/project_mgrs_corner_vs_centre_and_finite_but_absurd.md`, itself written during this same
branch's review) — a single occurrence, not a 2+ recurrence. No process-debt signal to raise.

## Acceptance boundary — what fixture/unit tests structurally cannot reach

Every test above exercises server-side math and HTTP wiring (MGRS parsing, the recompute
endpoint, the import-path migration itself). **None of it can prove that a running
mission-interpreter service, restarted to pick up this branch's code, still produces the same
nav-table numbers a pilot would read on the brief page** — that needs a live service, not a
fixture, because the whole point of this refactor is a *library swap* whose behaviour is meant to
be invisible at the wire. The one thing a fixture genuinely cannot see here: whether `dcs_coords`'s
SW-corner convention (vs. the old centre convention) produces a course/distance a pilot would
visibly notice as different from before — review.md's analysis says no (≤1 m at MI's always-5-digit
input), but that is a calculation, not an observation.

## Live acceptance — PENDING (live), folded into an existing open item

This branch has no acceptance test of its own to publish: it changes *how* MI-9's nav-edit feature
computes its numbers, not *what* the feature does. MI-9 Stage 1's own `#needs-flight` item (not yet
cleared — `mission-interpreter/ROADMAP/MI-9.md`, acceptance card
`docs/acceptance/2026-12-10-mi9-nav-edit-card.md`, branch `main`) already names exactly the
observable this refactor needs checked: restart both services, exercise the brief page's
Navigation-plan edit, confirm course/distance still reads sane. **One flight clears both** — this
refactor does not add a second, separate live-acceptance item; it rides the existing one. Per
root `CLAUDE.md`'s workflow, this does not gate the merge.

I did not execute the card's commands again myself for this pass (they were run and pasted
verbatim during MI-9's own DoD pass, and this branch's diff does not change the commands, ports,
or startup sequence — only the coordinate math underneath). The restart instruction in that card
("restart both... even if already running from an earlier build") already covers picking up this
branch's code.

## Inspect-and-adapt

Does this milestone's completion change what's next, or invalidate a downstream assumption? **Yes,
one thing, already acted on rather than left implicit:** `feature/hq-chart-layers`'s own RC-4 plan
(Stage 1: "the `dcs-coords` library, with world-model and body-layer migrated to it") is now
*more* done on `main` than that branch's own Stage 1 describes — this refactor additionally
migrated `mission-interpreter`, which RC-4 Stage 1 didn't name as a consumer. **I did not edit
`raster-chart-viewer/ROADMAP/RC-4.md`** (it exists only on `feature/hq-chart-layers`, outside this
worktree's reach, per the dispatching instructions) — noted instead below, for whoever merges that
branch next, to write on the entry file itself:

> RC-4 Stage 1 is already fully satisfied on `main` as of `refactor/dcs-coords`
> (`1acf7876..2259f527`) — `world-model` and `body-layer` were migrated via the cherry-picked
> commits this branch already carries (`43b8f631`, `97d46da6`, `aac555e8`, `c3199aa3`), and
> `mission-interpreter` was additionally migrated (not originally in RC-4's Stage 1 scope,
> `ce133f0d`). When `feature/hq-chart-layers` merges, mark Stage 1 done against the `main` state
> it will fast-forward from, not rebuild it.

No other downstream assumption is invalidated: MI-9 Stage 2 (send-to-Petrovich, outline only) was
already written with "no server-side trust in the sent route" left as an open question; this
branch's consequence (an MGRS typo can produce an arbitrarily-wrong-but-finite position with no
refusal) sharpens that open question rather than closing or contradicting it — flagged on MI-9.md
for whoever plans Stage 2 next.

## Knowledge Harvest

Ran `/notes-harvest dcs-coords-refactor` — mechanical extraction found nothing (no `plan.md`/
`implementation.md`; `review.md`'s "Required Fixes" section is empty). Reviewed `review.md`/
`security.md` by hand for non-obvious findings not already in `notes/` (checked via `grep` — no
hit): added two bullets to `notes/coordinate-transforms-and-projections.md` — the MGRS
centre-vs-corner convention finding, and `pyproj`'s finite-everywhere Transverse Mercator
behaviour (the thing that makes a missing region-bounds check a display defect, not a crash one).
No new topic file needed; `notes/notes-index.md` unchanged.

## Roadmap

- `mission-interpreter/ROADMAP/MI-9.md` Stage 1 — added a note under U2's bullet recording that
  `refactor/dcs-coords` superseded it (region-bounds refusal dropped, consequence stated, D1 "c"
  cited).
- Root `ROADMAP.md` — added a `dcs-coords` row (new shared library, no roadmap of its own, like
  Launcher's row) to the status table, since `.claude/scripts/subprojects.sh --code` now lists it
  and the table is meant to cover every `--code` subproject without a roadmap.
- `raster-chart-viewer/ROADMAP/RC-4.md` — **not edited** (exists only on
  `feature/hq-chart-layers`); the note that branch's merge needs is written above, in this report,
  per the dispatching instructions.

## Verdict

**PASSED**, scoped to tip `2259f527e0e30e6a04012348884fd3ed88d8f88c`. Live acceptance:
**PENDING (live)**, folded into MI-9 Stage 1's existing `#needs-flight` item — no new card
published, no new tag needed.
