# Definition of Done — WM-M11 Stage 3 (DCS World video game add-on)

**Scope of this verdict**: `feature/wm-m11-stage3` at tip `0d50ba4ecd154a0760cc0f21ee667cec340ca19d`
(this agent worked from a fresh branch `wm-m11-s3-dod` created at that exact commit, since the
worktree's own `HEAD` on entry was newer `main`, which does not contain this feature). This verdict
is scoped to that commit only; if the branch moves before merge, re-run.

## Code Quality

Touched subprojects, derived from `git diff --name-only` against the fork point
(`0da822ea2706ad67e79980f3038fddf68a8382dd`, `main`'s tip when this branch was cut): **world-model**
and **body-layer** (two files, `src/belief/tool_api.py` and `src/belief/tools.py`).

### world-model — full suite (no pytest-xdist available in this venv; ran serially)

```
ruff format --check src tests   -> 123 files already formatted
ruff check src tests            -> All checks passed!
cd world-model && mypy src      -> Success: no issues found in 74 source files
pytest tests -q                 -> 630 passed, 3 skipped
```

Matches the Reviewer's own final-pass counts (`review.md`'s `07632519` re-check: 630 passed, 3
skipped). **PASS.**

### body-layer — full suite

```
ruff format --check src tests   -> 249 files already formatted
ruff check src tests            -> All checks passed!
cd body-layer && mypy src       -> Success: no issues found in 102 source files
pytest tests -q (PYTHONPATH=src:../world-model/src)
```

Full-suite result: **3,506 passed, 4 xfailed, 2 failed**, plus **15 collection errors** on modules
that import `rules/sandbox.py`. All 17 failures/errors trace to one root cause, confirmed directly
(not assumed): **`lupa` is not installed in this dev venv at all**
(`/home/sg/Code/DCS-petrobrain/body-layer/.venv/bin/python3 -c "import lupa"` ->
`ModuleNotFoundError`; `pip show lupa` -> not found). `src/rules/sandbox.py:38` imports
`lupa.lua54` at module scope, so anything importing `rules.engine`/`body.py` transitively fails to
collect. This is a pre-existing, whole-venv dependency gap, documented in this project's own
auto-memory (*"WSL venv broken shebangs — use .venv/bin/python -m <tool>; lupa/xdist missing
here"*) and unrelated to this branch's two touched files (`belief/tool_api.py`, `belief/tools.py`
— neither is anywhere near the rules engine). Confirmed the 2 non-collection failures
(`test_check_rules_tool.py`) are the same cause: that test runs `tools/check_rules.py` as a
subprocess, which fails on the same `ModuleNotFoundError` before producing the stdout the test
expects.

**The two touched files' own tests, run directly**: `pytest tests/test_tools.py
tests/test_tool_api.py -q` -> **84 passed** (0.43 s) — matches Reviewer's `bb8f21a4` re-check count
exactly.

**Verdict: PASS, with an honestly-stated environment gap.** Every test that *can* collect and run
in this venv passes; the 2 failures and 15 collection errors are a dependency absence this branch
did not create and could not fix (installing `lupa` is an environment change, out of this diff's
scope). Not a silent skip — the exact files and the root cause are named above so a future reader
does not mistake "lupa missing" for "this branch broke 17 tests."

## No unhandled errors/panics, no debug output, no leftover TODOs

Scanned every touched `src/` file (`text_fold.py`, `store/{reader,writer,schema}.py`,
`query/search.py`, `api/server.py`, `tools/benchmark_wm_m11_stage3.py`,
`belief/{tool_api,tools}.py`) for `TODO`/`FIXME`/`XXX`/`print(`/`pdb`/debugger calls — none in any
source file. The one `print()` in `benchmark_wm_m11_stage3.py` is the tool's own intended CLI
output (prints its JSON report), not a debug leftover. Exception handling in the diff is all
explicit `ValueError`/`RuntimeError` raises with caller-side `try`/`except` turning them into HTTP
400s (`api/server.py`'s established `_require_float`/`_require_theatre` shape) — no bare `except:`,
no silent `pass`. The one `except sqlite3.Error:` in `api/server.py` (line 318, multi-theatre
connection resolve) predates this branch and is untouched by this diff.

## Scope & Correctness

- **Matches `plans/wm-m11-stage3/plan.md`** as amended by U1 (accent-insensitive folding, built),
  U2 (probe-store orphaning accepted, no code change needed — built as decided), and U3 (resident
  cache dropped mid-implementation — removal built, confirmed by `implementation.md`'s own U3
  section and a repo-wide grep finding no remaining `resident_cache`/`use_resident_cache`
  references, per `review.md`'s `d68d93b4` re-check).
- **Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/wm-m11-stage3`): prints
  U1, the only item spelled inside plan.md's "Decisions Requiring User Input" section with an
  `**Answered` line — the ledger's own mechanical scope. U2 and U3 are separate `## U<n>` sections
  added later in the same file (outside that section's format), so the script does not surface them
  mechanically; checked by hand instead:
  - **U1 — built.** `test_text_fold.py` (11 tests) and `test_query_search.py`'s folding tests;
    confirmed live against the real `syria-full.sqlite` store this session (`gumusler` ->
    `Gümüşler`/`Gümüşler Barajı`, confidence 1.0/0.6 — see Live Verification below).
  - **U2 — built as decided (no code change).** Orphaning accepted by the user
    (*"Orphan them, it's fine"*); `plan.md`'s own U2 entry and `review.md`'s confirmation that the
    "live-mission probe stores" question was already covered. Carried into the roadmap entry as a
    stated `#needs-flight` consequence (the rebuild the user runs will orphan any real on-disk
    probe store).
  - **U3 — built.** `implementation.md`'s own "U3 — resident cache (item 2) removed" section lists
    every file touched by the removal; `review.md`'s `d68d93b4` re-check confirms no remaining
    references.
- **No unplanned scope added silently.** The two security-driven additions (3-character query-length
  floor, `kinds=` cap) are both documented change requests that re-entered the Implementer ->
  Reviewer loop per `AGENTS.md`'s rule for Security change requests, not silent additions — both
  reviewed and approved (`review.md`'s two final entries).
- **No CLAUDE.md invariants violated.** No DCS install path is touched (query-layer-only change, no
  new extraction code); provenance/confidence fields are unchanged on every row this touches;
  `world-model/data/` is untouched; nothing here encodes an unverified forum claim — the
  Unicode-folding design was verified by direct execution against real examples, not asserted
  (`plan.md`'s own "Design: name folding" section, independently re-confirmed live this session).
- **All files already staged/committed** by the Implementer/Reviewer/Security passes before this
  DoD run — confirmed by `git status --porcelain` showing only this agent's own roadmap/notes/memory
  edits as new changes (see Handoff below).

## Testing

- Core logic (`fold_name`, the SQL prefilter, the 3-character floor, the `kinds=` cap) is covered by
  unit tests (`test_text_fold.py`, `test_query_search.py`) and, for the HTTP-layer validation, by
  `test_api.py`'s four new tests against a real running server.
- Tests are meaningful, not decorative: `review.md` records mutation testing for every required
  fix (reverting the gate/guard/validation and confirming the corresponding test turns red) — not
  just "a test exists."
- No existing tests were broken; the two incidental breakages the SCHEMA_VERSION bump and the
  (now-removed) resident cache caused were caught and fixed during implementation, not left for
  DoD to find (`implementation.md`'s "Notable Discoveries").

## Documentation

- **Reviewer findings addressed**: `review.md`'s one Required Fix (resident-cache mutation-blind
  tests) was mooted by U3's removal of the mechanism entirely, confirmed in the `d68d93b4` re-review
  (APPROVED, no required/optional fixes). Both post-hoc security-driven fixes (3-char floor, `kinds=`
  cap) were independently re-reviewed and APPROVED.
- **Accepted plan decisions** — see Scope & Correctness above; all three (U1/U2/U3) built or
  explicitly accepted-as-is, none silently dropped.
- **Non-obvious behaviour explained**: `text_fold.py`'s own docstring (per the plan) documents the
  five-letter explicit map and the script-transliteration limitation; `store/schema.py`'s
  version-history docstring was corrected by the performance pass to name `idx_feature_kind`'s real
  beneficiary (build-time `all_features`/`count_features`, not the per-poll path its first-draft
  comment claimed).

## Security

`plans/wm-m11-stage3/security-review.md` exists; **final verdict PASS** (batch
`a5073874..07632519`) — both required fixes (unbounded `features_by_ids` bind count on the `text`
vector; the independent `kinds=` vector) closed and re-verified by reproduction, not just by
re-reading the diff. `WM-B10` (the general `features_in_bbox` risk) stays open, predates this
branch, correctly out of scope.

## Performance

`plans/wm-m11-stage3/performance.md` exists; **verdict APPROVED — MONITOR**. One non-blocking,
measured risk tracked (short/common-needle decode cost in `find_place_by_name`, ~500-800ms on a
pathological one-letter-across-all-kinds query) — not required, reasoned, with a named cheap fix if
it ever becomes felt. Everything else measured clean against real full-theatre stores on this
machine.

## Live verification (this DoD pass, not fixture-only)

Ran the actual code on this branch against a **real, full-theatre store**
(`/home/sg/dcs-petrobrain-world-models/syria-full.sqlite`, schema v3, read-only, never written to
— copied to scratch and the *copy* migrated to v4: `ALTER TABLE feature ADD name_ascii`, backfilled
via this branch's own `text_fold.fold_name`, both new indexes created, `meta.schema_version` set to
`4`; migration itself took 0.59 s for 31,648 named rows):

- `tools/benchmark_wm_m11_stage3.py` against the migrated copy: `dam` -> 222 matches, 4.72 ms;
  `gumusler` -> 2 matches, 1.73 ms; `latakia` -> 13 matches, 2.01 ms; `LAT` -> 160 matches, 4.23 ms;
  `ja` -> 0 matches, 0.001 ms (rejected on length before any SQL runs). Consistent with the
  2026-12-07 benchmark note's ~600x figure.
- Started the real `api.__main__` server against the same migrated copy and hit `/find_place_by_name`
  with real HTTP requests (via `urllib`, `curl` being unavailable in this sandbox):
  - `text=LAT` (3 chars) -> `200`, 160 real matches.
  - `text=ja` (2 chars) -> `200`, `[]` — the 3-character floor rejecting live, over HTTP, not just
    in a unit test.
  - `text=gumusler` -> `200`, matches `Gümüşler` (confidence `1.0`, exact-under-folding) and
    `Gümüşler Barajı` (confidence `0.6`, substring) — the accent-insensitive design working against
    real OSM-sourced data, not a synthetic fixture.
  - `kinds=` with 20 distinct synthetic kind names -> `400`,
    `"query param 'kinds' names 20 distinct kinds, more than the 12 the store can ever produce"`.
  - `kinds=` as 33,000 raw commas (the security review's own repro shape, unencoded — an earlier
    attempt using `urlencode()` percent-encoded the commas to `%2C`, nearly tripling the payload
    and tripping the HTTP server's own request-line-length limit before reaching the app; redone
    with the literal shape) -> `200`, matches normally — empty-token flood correctly treated as "no
    `kinds` filter," no exception, no 500.
- Server and scratch copy cleaned up (process killed; scratch `.sqlite` left under this session's
  own scratchpad, not in the repo).

This closes the gap a fixture-only pass cannot reach: real diacritic-bearing place names, the real
distribution of match counts across a full theatre, and the HTTP layer's actual request handling —
not just the unit tests' synthetic fixtures.

## Acceptance boundary — what this cannot reach from here

**The schema rebuild itself was not run.** `world-model` builds a theatre from DCS-install files
(`towns.lua`, `beacons.lua`, `.routes`, SRTM tiles, an `.osm.pbf`) that exist only on the user's
Windows/DCS box; this agent verified the *query* code against a *migrated copy* of an existing real
store, which proves the new column/indexes/query logic are correct on real data, but does not prove
`store.writer.insert_features`'s own `name_ascii` computation survives a real `build_world_model.py`
run end-to-end (the migration script above computed `name_ascii` with the same `fold_name` function
the writer calls, but through a hand-written loop, not through `insert_features` itself during a
real multi-stage build). **Also unverified from here**: that a rebuilt-then-orphaned probe store
correctly falls back to base-only elevation/surface_type in a live mission (the code path is
tested, `test_describe_position.py`'s "wrong schema version" fixtures; the live consequence on the
user's actual Windows probe stores is not something this worktree can observe).

## #needs-flight / live acceptance

Tagged on `world-model/ROADMAP/WM-M11.md`'s Stage 3 entry. **PENDING (live)**: the user runs the
real rebuild (`world-model/RUN.md` §3.2, `tools/build_world_model.py`) on the Windows/DCS box for
each theatre they use, which both picks up `SCHEMA_VERSION` 4 and orphans any existing
`<region>-probe.sqlite` (accepted, U2). Per root `CLAUDE.md`'s workflow rule, this does not gate the
merge — DoD passing is the merge trigger, and the rebuild is recorded as outstanding on the entry
itself. A test card is not published for the rebuild step itself (it is a single documented CLI
command the user already knows how to run, per `RUN.md`, not a new or ambiguous procedure); it *is*
worth a short follow-up flight to confirm `find_place` in a real crew-tool conversation still reads
naturally with the new matching behaviour, once a theatre is rebuilt.
