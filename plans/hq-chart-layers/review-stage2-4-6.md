# Review: RC-4 Stages 2.4, 2.4b, seam-anchor fix, 2.5, U21, 2.6

DCS World video game add-on (Petrobrain / raster-chart-viewer). Nothing reviewed here is
real-world; "navaids" are simulated DCS beacons and "the chart" is a game map picture.

Scope: `git diff 2ec24f92^ a3c46848 -- raster-chart-viewer plans/hq-chart-layers` (2ec24f92 is
Stage 2.4's own first commit; the earlier Stage 2.3 review — `review-stage2-3.md` — is the prior
baseline). Merge `171d2720` (second parent `origin/main`) is excluded from "this batch's" claims
except where it touches files this batch also touches (`index.html`), checked separately below.
Branch `feature/hq-chart-layers` merged `--ff-only` into this review worktree at tip `a3c46848`
("RC-4 U22: no flight test, the desk check is the acceptance; other terrains next, Caucasus on
the 32m tier").

Inputs read in full: `plans/hq-chart-layers/plan.md` ("Stage 2, revised" onward; U12, U15, U17,
U19–U22), `implementation.md` (Stage 2.4 through Stage 2.6, "Resumed 2026-12-14"),
`raster-chart-viewer/CLAUDE.md`, root `CLAUDE.md`, prior reviews and agent-memory for this
feature. Code review was split three ways (parallel forks of this role, same worktree, no
isolation needed since each owned a disjoint file set) and each finding below was independently
confirmed by me, not taken on the forks' word alone — see "How this was verified."

## Review Summary

The redesign story in `implementation.md` is unusually honest about its own false starts, and
checking it against the actual diff confirms that honesty: the Stage 2.4b "481 m" stop-and-report
finding really was found by validating a derived field (the TM-offset correction) against an
independent direct measurement, exactly as the later "Notable Discoveries" entry generalises it;
the pixel-space redesign that followed really does carry no `base_model` term back into the fit;
the per-side anchor-attribution and `_cell_corners` line-intersection fix really do what the log
says, each confirmed by a targeted mutation that went red for the stated reason. The Coons-patch
math, point-in-polygon ownership, `split_segment`'s gap guard, the `navaid_gate`-survives-a-watch-
rebuild fix, `sheet_shifts`, and the U12 fits-dir/gitignore change all check out against the
source, not just the log, with real (non-decorative) test coverage and clean `ruff`/`mypy --strict`/
`pytest`/`node --test` runs reproduced independently in this review (349 passed/2 skipped;
323 JS passed; `mypy --strict` clean on `src` and on every touched test/tool file — see below).

One required fix was found, in code new to this batch and not covered by the Stage 2.3 security
pass: the new `PUT /api/v1/fits/<terrain>/<tier>` route builds its write path from an
unvalidated URL `tier` segment, where every comparable existing route (`_calibration_store`,
`_handle_tier_info`) checks terrain *and* tier against a known set before trusting either. This
is a real path-traversal primitive on a server the project's own docs say runs as Windows
`python.exe`, reachable by any LAN peer under this subproject's declared "no auth" posture.

## Required Fixes

- **Path traversal via unvalidated `tier` in `PUT /api/v1/fits/<terrain>/<tier>`** —
  `raster-chart-viewer/src/raster_chart_viewer/server.py:341-389` (`_handle_put_fit`), route
  table at `server.py:160` (`_API_FITS_RE = re.compile(r"^/api/v1/fits/(?P<terrain>[^/]+)/(?P<tier>[^/]+)$")`).
  - `terrain` is checked against the known `terrains` dict (line 345). `tier` is never checked
    against anything — not against `index.tiles_for_label(tier)` the way `_handle_tier_info`
    (line 517-530) checks it, and not against the known-pairs dict the way `_calibration_store`
    (line 394-403, used by every calibration route) checks `(terrain, tier)` before returning
    anything but 404. `parse_fit` (`chartfit.py:528-567`) only requires `tier` to be "a non-empty
    string" (line 537-541) — no format restriction, no membership check.
  - Line 389: `_write_json_atomic(fits_dir / f"{terrain}-{tier}.json", body)` builds the write
    path directly from that unvalidated string. `_write_json_atomic` (`server.py:246-254`) calls
    `path.parent.mkdir(parents=True, exist_ok=True)` before writing, so it will create missing
    intermediate directories along whatever path results.
  - The route's own equality check (`fit.terrain != terrain or fit.tier != tier`, line 356) only
    requires the body's `tier` to match the URL's `tier` string — both are attacker-controlled,
    so this buys no protection.
  - `_API_FITS_RE`'s `[^/]+` excludes forward slash but not backslash. `raster-chart-viewer/CLAUDE.md`
    ("Chart fit (RC-4, Stage 2)") documents this server as running as Windows `python.exe`, and
    `pathlib`'s Windows path handling treats backslash as a separator. A `tier` value such as
    `x\..\..\..\..\Windows\Tasks\evil` passes the regex unchanged (no slash), and I confirmed
    with `ntpath.normpath` that four `..` segments from a `fits_dir` four levels deep (e.g.
    `C:\Users\sg\raster-chart-viewer\state\fits`) land outside it entirely, at an
    attacker-chosen location the server process can write to.
  - **Failure scenario:** any device on the LAN (API posture: "no auth", `CLAUDE.md`'s own words)
    sends `PUT /api/v1/fits/Syria/x\..\..\..\..\Windows\Tasks\evil` with a JSON body whose
    `tier` field matches that string and whose `pieces`/`accept_median_m`/`accept_max_m` pass
    `parse_fit` and the gate re-check (all attacker-controlled; the gate bar is loose — 1000 m
    median / 2000 m max — and nothing here requires the pieces to describe anything real). The
    Windows-hosted server process writes a JSON file at the attacker's chosen path, outside
    `--fits-dir` and outside the repo's own directories.
  - **Fix:** validate `tier` the same way every sibling route already does — check it against the
    terrain's own known tiers (`index.tiles_for_label(tier) is not None`) or against
    `calibration_stores`'s own `(terrain, tier)` keys, returning 404 for an unknown tier, before
    `_handle_put_fit` does anything with the string. This is not a new mechanism; it is applying
    the pattern this file already uses everywhere else to the one route that skipped it.
  - This was not caught by the Stage 2.1-2.3 security pass (`security-stage2-1-3.md`, which
    predates this route's existence) or by any later security pass — none has yet run on
    [2.4, 2.5], per `implementation.md`'s own "still owed before merge" list. It is in scope for
    this review because the task brief named `PUT /api/v1/fits` path construction explicitly.

## Optional Refinements

- **`handleTap`'s navaid-ring comment says "east" while offsetting the y-component** (the
  projected-second-point technique that converts `radius_px` to an on-screen radius under zoom,
  `static/calibration.js` near line 904). Cosmetic only — confirmed the offset itself is correct
  and zoom-aware; only the comment's compass word is wrong.
- **`U14`'s per-sheet "good" bar is referenced by name only in a source comment**
  (`paper_sheets.py:601-606`, `CELL_GOOD_HELDOUT_MEDIAN_M`/`_MAX_M`), not in `implementation.md`'s
  prose, which is why `accepted-items-ledger.sh` flags U14 as "never named." The comment's own
  text ("same reasoning as Stage 2.4's U14") is a real, traceable justification for the adapted
  50 m/150 m per-*cell* bar (vs. U14's 40 m/100 m per-*sheet* bar) — the model changed out from
  under U14 (U20), and the code carries that lineage forward correctly. Not a required fix; would
  be worth one sentence in `implementation.md` so the ledger script stops flagging it for the next
  reviewer. (Same applies to U3/U5/U16, all from stages before this batch's scope and already
  resolved by earlier reviews — not re-checked here.)
- **RC-4's roadmap headline** (`raster-chart-viewer/ROADMAP/RC-4.md`) still reads "...a Syria 32m
  chart-pixel <-> DCS x/z fit good to ~100 m," written before U21 split that single number into
  "the per-cell graticule fit holds to ~23 m" vs. "the navaid gate is a coarse plausibility check,
  not an accuracy measure" (median 663 m / max 1735 m, U21). The entry's own "Resumed 2026-12-14"
  paragraph immediately below gives the real numbers, so a reader is not actually misled, but the
  headline sentence itself is now imprecise about which number is ~100 m. Cosmetic; not required.

## What I verified myself, not only from the implementation log or the forks' reports

- Fast-forward merge to `a3c46848` from a clean, ancestor `HEAD` (`git merge-base --is-ancestor`
  confirmed before merging).
- The hand-merge of `index.html` in `171d2720`: `URL_PARAMS` is declared once, before use; the
  branch's own duplicate `pageParams` is gone; both `hqSheetsController` and
  `calibrationController` are wired into `openTier` alongside main's `gridController`/
  `snailController`. Clean.
- `raster-chart-viewer/.gitignore` covers `state/` and `fits/`; `git ls-files` for both is empty;
  no DCS-derived data, chart image, or real fit file anywhere in this batch's git history.
- `__main__.py`'s `--fits-dir` default genuinely resolves to `<state-dir>/fits` (U12's fix).
- Independently reproduced, from inside `raster-chart-viewer/` against the subproject's own
  `.venv`: `ruff format --check src tests tools` (38 files, clean), `ruff check src tests tools`
  (clean), `mypy --strict src` (14 files, clean), `mypy --strict tests tools` (same 4
  pre-existing, untouched-by-this-batch failures implementation.md already names —
  `test_warmup.py`/`test_discovery.py`/`test_ddsmip.py`/`test_cache.py`, zipfile-overload and one
  unrelated `misc` error, plus the expected `pyproj`-not-installed error in `dcs-coords` — none in
  a file this batch touches), `pytest tests/ -q` (349 passed, 2 skipped, matching the log exactly),
  `node --test tests/js/*.test.mjs` (323 passed, matching the log exactly). This directly re-ran
  the wider `mypy --strict` bar a prior Stage 2.1/2.2 review self-imposed beyond what
  `commit-quality-gate.sh` covers (agent-memory's own standing lesson that this bar erodes if not
  re-applied every round) — it held.
- The path-traversal finding above: read `_handle_put_fit`, `_API_FITS_RE`, `parse_fit`, and the
  comparable `_calibration_store`/`_handle_tier_info` patterns directly; reproduced the Windows
  path-climb with `ntpath.normpath` by hand rather than taking the fork's description on trust.

Three forks of this role covered disjoint file sets in parallel (the Coons/curve-model math in
`paper_sheets.py`/`chartfit.py`; the server API/round-trip/navaid-identity/fits-dir side; and
`calibration.js`/docs-vs-code/general test-gap scan). Each ran targeted mutation tests (forcing
`_line_intersection` to `None`, `_anchor_fits_cell` to always-reject, `split_segment`'s gap guard
to drop its `None` check, `_carry_navaid_gate` to a no-op, `sheet_shifts`' threshold to a value
that would hide a real shift) and confirmed each went red for the stated reason before restoring
the file, confirmed by `git status --porcelain`/`git diff` being empty afterward. I did not re-run
every one of their mutations myself, but did independently re-run the baseline suites and
independently confirmed the one required fix by reading the source myself end to end.

## Checklist items not covered by a required fix, checked and clean

- **Edge ownership / inverse / non-finite handling**: `PolyPiece` parsing rejects non-finite
  bounds/coefficients at `parse_fit`; `xz_to_px`/`px_to_xz`/`metres_to_px` return `None` rather
  than propagating NaN/Inf; `_point_in_polygon` is boundary-inclusive, ray-casting, correct;
  piece ownership at a shared edge is made single-valued by a *deterministic* build order
  (`sorted(cell_results)`), not by incidental dict ordering.
- **`split_segment`/HQ polylines at seams**: terminates via bounded bisection; the gap guard
  (`a is None or b is None or a is b: continue`) is real and test-defended (confirmed by mutation).
- **`PUT /api/v1/fits` validation and gate re-check** (apart from the tier issue above): finite/
  non-negative checks on `accept_median_m`/`accept_max_m`, and the server independently re-checks
  the claimed numbers against `GATE_MEDIAN_THRESHOLD_M`/`GATE_MAX_THRESHOLD_M` rather than trusting
  the caller — confirmed by reading the code, not the log.
- **Beacon ring identity between push and report**: one id format (`<callsign>.<type>`),
  de-duplicated once per `beacons.lua` read, threaded verbatim through click/report/UI with no
  case-folding or trimming ambiguity found.
- **Results-document round trip**: the `navaid_gate`-wiped-by-a-watch-rebuild defect
  `implementation.md` reports finding and fixing (`_carry_navaid_gate`) is correctly wired at both
  call sites (`cmd_calibrate_once`, `_calibrate_watch_loop`) and test-defended
  (`tests/test_fit_chart_watch.py`, confirmed meaningful by mutation).
- **`sheet_shifts`**: implements U21's mean-miss-vector check as specified
  (`>= 500 m` and `>= 0.7` of the mean miss, `>= 3` points), test-defended by mutation.
- **`calibration.js` tap handling**: navaid-gate mode returns unconditionally in `handleTap`, no
  fallthrough/double-recording path exists; the module holds no lat/lon or projection math, per
  the plan's own constraint for this file; hit-test/tap-vs-drag thresholds are named constants.
- **Docs vs. code**: `CLAUDE.md`'s "Chart fit (RC-4, Stage 2)" section's commands and defaults
  all verified against `fit_chart.py`'s argparse and `__main__.py`'s actual wiring;
  `local-gate`/`grid100-gate` removal confirmed clean by independent grep.
- **No TODO/FIXME/debug debris** introduced in this batch; `test_fit_chart_watch.py` and
  `test_main_args.py` are both real, targeted tests, not smoke tests.

## Verdict

**APPROVED WITH MINOR FIXES** — one required fix (the `tier` path-traversal gap in the new
`PUT /api/v1/fits` route), everything else in scope checks out against the source and against
independently reproduced tests/mutations. Re-review of the fix is not expected to be large (it is
the same validate-before-trust pattern already used by two sibling routes in the same file), but
per this project's standing rule a Security- or review-requested change still goes back through
Implementer -> Reviewer, not straight to DoD.

Outstanding before merge, named in `implementation.md` and not something this review changes:
performance and security deep-analysis passes for the [2.4, 2.5] batch have not yet run (the
Stage 2.1-2.3 security pass predates this code); Stage 5's own acceptance is the desk check
described in U22 (no flight test is possible or expected for this feature), not a live-DCS
check — the branch to fly, once merged, is `main`.

## Review Confidence

Full read of the plan/implementation-log sections in scope, full independent re-run of the
subproject's format/lint/type/test commands, and direct reading (not log-trusting) of every file
named in the task brief's checklist, with the required fix confirmed by hand rather than taken from
a fork's report alone. Three parallel review forks each ran their own mutation tests on their own
file subset; I did not re-run every one of those mutations personally, so that slice is
spot-checked via their reported red/green results plus my own independent reading of the same
code, not a from-scratch re-mutation by me.
