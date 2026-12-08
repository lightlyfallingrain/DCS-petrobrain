# WM-M11 — Provenance out of the LOS primitive

- [ ] **WM-M11 — RESCOPED 2026-10-16 and 2026-12-03: Stages 1 (the LOS primitive's provenance), 2
  (the stored vertical error) and 4 (build time) are REJECTED; Stages 3 and 5 stand. Filed 2026-10-05,
  Stage 3 done 2026-12-08 (`feature/wm-m11-stage3`), Stage 5 not started.** #status/open · **queued after `[[BL-B150]]`, ahead of `[[BL-B144]]`** (user, 2026-12-03)

  **Stage 3 done 2026-12-08.** Both standing items shipped: `idx_feature_kind` + `feature.name_ascii`
  (`SCHEMA_VERSION` 3 → 4) and `find_place_by_name`'s SQL-side `instr()` prefilter with
  accent-/case-insensitive folding (`text_fold.fold_name`, U1). Item 2 (the resident cache) was
  added then dropped mid-implementation (U3) once measured stale — see the dated note in the Stage
  3 entry below. A 3-character query-length minimum and a `kinds=` cap (`_MAX_KIND_FILTERS = 12`)
  were added during the security pass, both closed. Measured on `syria-full.sqlite`
  (`research/2026-12-07-wm-m11-stage3-benchmark.md`): `find_place_by_name` ~600× faster (1.2 s →
  2–5 ms on realistic needles); `describe_position` only marginally faster (~50 ms → ~48 ms at the
  theatre centre) because the dominant cost turned out to be the road lookup, not the rare-kind
  scan the milestone was filed against — filed as `[[WM-B17]]`, out of this stage's scope. The
  `SCHEMA_VERSION` bump requires the rebuild the user already accepted (2026-12-03) and orphans
  any existing `<region>-probe.sqlite` (U2, accepted: "orphan them, it's fine") — **`#needs-flight`:
  the user runs the rebuild on the Windows/DCS box and a fresh probe-data mission before this is
  live on `main`.** DoD (full suite, both touched subprojects): world-model 630 passed/3 skipped;
  body-layer 3,506 passed/4 xfailed, plus 2 pre-existing failures and 15 pre-existing collection
  errors, all from a missing `lupa` package in this dev venv, unrelated to this diff — see
  `dod-check.md`.
  **Milestone-completion question**: Stage 3's completion does not change Stage 5's scope or
  invalidate anything Stage 5 relies on — Stage 5's four items (the `.routes` plausibility
  fallback, `check_schema_version`'s one caller, the read-write API socket, `--srtm-grid-spacing-m`
  validation) are independent of the query layer and untouched here. The one thing it does change:
  `[[WM-B8]]` (the fixture-scale elevation grid this milestone's own note said "should not land
  before Stage 3 is decided") is moot — it was separately REJECTED 2026-10-16, so nothing was
  waiting on this. `[[WM-B9]]` (`find_place_by_name` scans ~49k rows) is the backlog entry Stage 3
  item 3 fixes; closed below.

  **User direction, 2026-10-16:** *"WM-* could cleanup and reject the LOS items."* Taken at its
  word for the LOS half and **deliberately not wider**, because this milestone is only
  partly about line of sight and rejecting it whole would silently drop work that has nothing to do
  with it:

  | stage | subject | disposition |
  |---|---|---|
  | 1 | `line_of_sight_clear` returns a bare `bool` and answers `True` when every sample is void | **REJECTED** — it is an *offline test oracle* now, with zero live call sites (`[[BL-11]]` Stage 4's fail-closed gate), and `[[WM-B8]]`, the fixture work that would have consumed it, is rejected with it |
  | 2 | the measured vertical error must live in the store, not in a research note | **REJECTED 2026-12-03** (user, "Cleanup 2026-12-03" below). Until then it stood: its LOS framing is dead, but the mechanism protects *every other* elevation consumer, and `11.52` still appears in zero lines of code while `_TERRAIN_TOLERANCE_M = 12.0` is a hand-copy of it. Scopes `[[WM-B3]]` |
  | 3 | two cheap query-layer fixes, rebuild-gated | **STANDS** — not about LOS |
  | 4 | the build is ~82 minutes, not 449 s, and two stages are 90% of it | **REJECTED 2026-12-03** (user, "Cleanup 2026-12-03" below) |
  | 5 | the fix-now security items that are not about provenance | **STANDS** — not about LOS |

  **So this entry keeps its number and loses its headline.** Its own 2026-10-08 note already said
  Stages 3–5 *"become the milestone's centre of gravity"*; that is now the whole of it. The title
  still names the LOS primitive and is retained unchanged so the rejection is visible to anyone
  following a citation rather than reading the table.

  **The one thing the rejection costs, stated plainly:** Stage 1's defect is real and stays real —
  an offline oracle that answers *"clear"* when it has no data will make tests built on it pass
  silently. Nothing now plans to fix that. If offline LOS is ever load-bearing for a test anyone
  trusts, this stage comes back with `[[WM-B8]]`. From the two whole-subproject passes run on `main` @ `19143fa`
  after the first DCS-LOS sortie — `research/2026-10-05-security-audit.md` and
  `research/2026-10-05-performance-review.md`, directed by
  `aircraft-layer/research/2026-10-05-dcs-los-first-sortie-log-analysis.md`.

  **Why a milestone and not backlog items**: three of these must land *with* the [[WM-B1]] + [[WM-B6]]
  full-theatre rebuild or they cost a second one, and the rebuild is already committed.

  **REVISED 2026-10-06 BY USER DIRECTION — the primitive is testing-only, which re-ranks this
  milestone's own stages.** The user, reading the reports that produced it:

  > *"As discussed when doing the DCS LOS change, world model LOS _must not be used_. It is to be a
  > *testing* only tool, not for live flight. Not only because of performance, but especially for
  > *correctness*."*

  **CONFIRMED 2026-10-08 — the consumer is gone, not just going.** `body-layer`'s [[BL-11]] Stage 4
  steps 3-4 shipped and DoD-passed (`feature/bl11-stage4-fail-closed`): `visibility.py`'s gate 4
  now fails closed on `candidate.live_los_clear` alone, and `line_of_sight_clear` is re-exported
  into that module's namespace unused by any call below it — kept importable only so
  `test_visibility.py`'s negative-space tests can assert it is never invoked. Verified directly
  (`grep -n "line_of_sight_clear" body-layer/src/perception/*.py`): the only remaining call sites
  are the re-export, its own definition in `geometry.py`, and offline/fixture test code. **So
  `line_of_sight_clear` is now a purely offline/testing-only primitive in practice, not just by
  intent** — which is exactly what the user's direction below asked for, and what makes Stage 1's
  bug below a fixture-correctness question rather than a live-correctness one. Three consequences
  for the stages below, and the
  correction is kept visible because the reports got this wrong in a specific, instructive way —
  they proposed making a silent fallback *observable*, which is right for a fallback allowed to
  exist and wrong for one that must not run:

  - **Stage 1 still stands, and the bug is still real** — an offline test oracle that answers
    "clear" when it has no data is worse than useless, because the tests built on it
    ([[WM-B8]]'s fixture grid is the intended consumer) would silently pass. But its *urgency* drops
    from "a live gate is lying to the pilot" to "a test oracle will lie to us".
  - **Stage 2 keeps its priority for a different reason.** Deriving the tolerance from the store no
    longer protects a live gate; it protects every *other* elevation consumer, and it is still
    [[WM-B3]]'s literal mechanism. The 12 m constant itself is now out of the live path along with
    its only caller, which the user had already said in
    `docs/acceptance/2026-10-05-sortie-feedback.md`: *"becomes obsolete and incorrect. It may be
    used in test code when LOS is simulated offline, but must not be used in actual code."*
  - **Stages 3–5 are unaffected and become the milestone's centre of gravity** — they are about the
    query layer, the build and the store, none of which depends on the LOS primitive's fate.
    Stage 3 in particular is still rebuild-gated.

  **Stage 1 — `line_of_sight_clear` cannot say where its answer came from, and returns `True` when
  it knows nothing.** `query/line_of_sight.py:125-180` returns a bare `bool`: no source, no
  tolerance, no record of how many samples were skipped. A sample with no elevation data
  `continue`s, so **outside grid coverage (7.4 % void cells in `syria-full`) every sample can be
  skipped and the function returns `True`** — "no evidence of terrain" rendered as "sightline
  clear", which is the *admitting* value at the consumer. Its own docstring says absence must never
  manufacture an outcome either way; the return type makes it do exactly that. The loss propagates
  to all three consumers, including across the HTTP seam to mission-interpreter, and it is the
  world-model half of body-layer's 77 %-silent-fallback finding ([[BL-B31]], [[BL-11]] Stage 4).

  Note what makes this a real design lesson rather than an oversight: **provenance discipline in
  this subproject is excellent and this function is the exception.** Thirteen `*Info` dataclasses
  each carry `provenance` + `confidence` + `position_uncertainty_m`, and `grid_provenance()` exists
  *specifically* so an SRTM grid is never reported as DCS-probed. The well-implemented sibling is
  what made the gap invisible for a month.

  **Stage 2 (REJECTED 2026-12-03) — the measured vertical error must live in the store, not in a research note (scopes
  the open [[WM-B3]], does not replace it).** `build/validate.py:192`'s `compare_probe_to_srtm`
  computes the DCS-vs-SRTM mean/stddev and its only caller **prints it to stdout for a human to
  paste into a note**. `11.52` appears in this file and five research notes and in **zero lines of
  code**, while `_TERRAIN_TOLERANCE_M = 12.0` (`query/line_of_sight.py:122`) is a hand-copy of it —
  now applied unchanged to Afghanistan, whose error has never been measured (that build note's own
  line 119: *"not attempted this session"*), and WM-M4's Gemerek measurement was **28.02 m stddev,
  2.4× the number the constant is sized to**. Four steps, no schema bump: write the alignment
  report into the elevation `grid` row's existing `stats_json`; add `grid_vertical_error_m()`
  beside `grid_provenance()`; add `vertical_stddev_m` to `ElevationInfo`; have
  `line_of_sight_clear` derive its tolerance from the store. A theatre built without a probe
  cross-check then **cannot silently inherit another theatre's error budget**.

  **Stage 3 — the two cheap query-layer fixes, and they must ride the rebuild.**
  1. **`feature` has no index at all** beyond its implicit PK (`store/schema.py:47-60`).
     `CREATE INDEX idx_feature_kind ON feature(kind, id)` costs 0.1 s and +2 MB and takes
     `describe_position` 40.8 → 27.8 ms. **Adding it later costs another full rebuild.**
  2. **`nearest_feature` spends 73 % of `describe_position` proving that 86 features are not
     nearby.** `features_in_bbox` collects every R*Tree-overlapping id *regardless of kind*, then
     kind-filters in a second query — so `ridge` (12 features theatre-wide), `valley` (12),
     `airfield` (35) and `runway` (27) each exhaust all four `_EXPANDING_RADII_M`, the fourth being
     a 60×60 km bbox: 29.8 ms of a 40.8 ms call. Holding those 86 resident is **0.296 ms total,
     101× cheaper**, with a 91 ms one-time load. This is on body-layer's per-poll path via
     `CalloutScheduler.tick`, so it compounds with [[BL-11]] Stage 3 — measure after both, not after
     either.
  3. **`find_place_by_name` decodes ~49.5k rows to answer one name search** (added 2026-12-07 from
     the mission-interpreter session, by user direction; **user picked option 1**). Measured on
     `syria-full.sqlite` via HTTP `GET /find_place_by_name`: **0.74–0.97 s per call**; MI-7 had run
     ~350 calls per mission (~286 s) before it narrowed to trigger-zone names, and each call is still
     slow. Cause: `query/search.py:92` calls `all_features(conn, PLACE_KINDS)`, which loads and
     decodes every settlement/named_place/navaid/airfield row, `geom_json` (settlement outlines)
     included, then substring-matches in Python. Syria: settlement 26,182 (3,817 named),
     named_place 23,177, navaid 151, airfield 35, of ~360k rows total.
     - **Option 1 (chosen): filter in SQL before decoding** — `WHERE kind IN (…) AND name IS NOT NULL
       AND name LIKE '%' || ? || '%' ESCAPE '\'`, escaping `%`/`_`/`\` in the user text; keep the
       Python `.lower()` check on returned rows for exactness. Same result shape and order
       (exact-match first, confidence 1.0 vs substring 0.6, then by name). **No schema change, no
       rebuild** — unlike items 1–2, this one is not rebuild-gated. Expected ~0.8 s → tens of ms;
       **measure before/after on `syria-full.sqlite`**.
     - **Caveat to check when building:** SQLite `LIKE` folds case for ASCII only, while Python
       `.lower()` folds Unicode. A name whose case differs from the query only in a non-ASCII letter
       would be dropped by the prefilter. Check whether any stored names are non-ASCII before relying
       on `LIKE` alone; if they are, prefilter on something case-neutral and leave case to Python.
     - **Not now:** option 2, an index on `(kind, name)` (rides the same rebuild as item 1, or a
       `CREATE INDEX` per store) — only if option 1 is still slow. Option 3, FTS5 trigram — not
       needed at this size.

     **DROPPED 2026-12-08 (U3).** Measured on a syria-v4 migrated copy
     (`research/2026-12-07-wm-m11-stage3-benchmark.md`): `ridge`/`valley` have held ~235k rows each
     since WM-M10, well above the 2,000-row resident-cache gate, so only `airfield`/`runway` would
     ever go resident in practice — saving ~3.6 ms of ~50 ms per `describe_position`, not the 101×/
     0.296 ms figure above, which was sized against the pre-WM-M10 86-feature count. User direction:
     drop it (the implementer's own recommendation). `use_resident_cache`, `_resident_cache`,
     `_resident_cache_key`, `_resident_features`, `_RESIDENT_CACHE_MAX_FEATURES` and the
     `describe.py` wiring were removed; item 1 (`idx_feature_kind`) and item 3
     (`find_place_by_name`) stand unchanged. The ~40 ms road-network cost this measurement surfaced
     is filed as [[WM-B17]].
  3. **`find_place_by_name` decodes ~49.5k rows to answer one name search** (added 2026-12-07 from
     the mission-interpreter session, by user direction; **user picked option 1**). Measured on
     `syria-full.sqlite` via HTTP `GET /find_place_by_name`: **0.74–0.97 s per call**; MI-7 had run
     ~350 calls per mission (~286 s) before it narrowed to trigger-zone names, and each call is still
     slow. Cause: `query/search.py:92` calls `all_features(conn, PLACE_KINDS)`, which loads and
     decodes every settlement/named_place/navaid/airfield row, `geom_json` (settlement outlines)
     included, then substring-matches in Python. Syria: settlement 26,182 (3,817 named),
     named_place 23,177, navaid 151, airfield 35, of ~360k rows total.
     - **Option 1 (chosen): filter in SQL before decoding** — `WHERE kind IN (…) AND name IS NOT NULL
       AND name LIKE '%' || ? || '%' ESCAPE '\'`, escaping `%`/`_`/`\` in the user text; keep the
       Python `.lower()` check on returned rows for exactness. Same result shape and order
       (exact-match first, confidence 1.0 vs substring 0.6, then by name). **No schema change, no
       rebuild** — unlike items 1–2, this one is not rebuild-gated. Expected ~0.8 s → tens of ms;
       **measure before/after on `syria-full.sqlite`**.
     - **Caveat to check when building:** SQLite `LIKE` folds case for ASCII only, while Python
       `.lower()` folds Unicode. A name whose case differs from the query only in a non-ASCII letter
       would be dropped by the prefilter. Check whether any stored names are non-ASCII before relying
       on `LIKE` alone; if they are, prefilter on something case-neutral and leave case to Python.
     - **Not now:** option 2, an index on `(kind, name)` (rides the same rebuild as item 1, or a
       `CREATE INDEX` per store) — only if option 1 is still slow. Option 3, FTS5 trigram — not
       needed at this size.

  **Stage 4 (REJECTED 2026-12-03) — the build is ~82 minutes, not 449 s, and two stages are 90 % of it.** [[WM-M7]]'s 449.3 s
  figure predates WM-M9/WM-M10/geomorphons and used a **1000 m** grid; the current 500 m default is 4× the
  cells. The authoritative figure is `research/2026-10-05-afghanistan-theatre-build.md`: terrain
  semantics **2640.2 s (54 %)**, road junctions **1751.1 s (36 %)**, `.routes` walk 320.2 s, SRTM
  grid 136.8 s, OSM overlay 85.9 s. Any rebuild plan sized against 449 s is wrong by an order of
  magnitude, and [[WM-B1]] + [[WM-B6]] both bump cache-invalidation constants, so the forced rebuild
  pays **every** stage cold.
  - **The junction cost is a re-parse, not a scan.** `.routes` polylines are stored *unclipped*
    (`build/ingest_roadnet.py:23`) at ~5,600 points / ~120 KB `geom_json` each, and
    `build/ingest_junctions.py:211` calls `features_in_bbox(conn, ["road"], padded)` per 5 km chunk
    — so each road is `json.loads`ed once per chunk its *bbox* overlaps. Afghanistan: 57,288 chunks
    × ~11 roads ≈ **77 GB of JSON traffic**, which at 50–100 MB/s lands on the measured 1,751 s.
    **Syria has 9.3× the roads.** Inverting the loop (one parse per road into a chunk-keyed vertex
    table) should take it to tens of seconds.
  - **No `PRAGMA` anywhere in `src/`** — `journal_mode=delete`, `synchronous=FULL` throughout.
    Safe to relax for the base store and the OSM cache, both delete-and-recreate; **not** for
    `terrain_cache`, whose resumability needs real durability.
  - Two terrain-stage items worth ~800 s between them: `skeleton.thin()` allocates two
    `(8,rows,cols)` **int64** stacks per sub-pass for values bounded by 8, and `_smooth_for_storage`
    runs its deviation check on 16× the points *before* the decimation whose own check its docstring
    says makes it redundant.

  **Stage 5 — the fix-now security items that are not about provenance.**
  - **A `.routes` route failing its own `_directions_plausible` check increments a counter and
    falls through** (`query/routes.py:160-174`), becoming a `confidence={"geometry":"high"},
    position_uncertainty_m=0.0` road. `store/container.py:51-59` documents that this already
    happened — road `id=3711` in the Latakia store, caught by a *separate* validation pass, not by
    the counter.
  - **`check_schema_version` has exactly one caller and it is a write path**; `grep schema_version
    body-layer/src` returns nothing, and `store/reader.py:402` asserts the opposite in a comment
    ("which `check_schema_version` already refuses to open") — false on every read path.
  - **`api/__main__.py:46` opens the authoritative store read-write** behind the `0.0.0.0` no-auth
    socket, when `pipeline.open_region_db` already does it correctly. A typo'd `--db` silently
    creates an empty store and the server starts cleanly.
  - **`--srtm-grid-spacing-m` is unvalidated**: a negative value yields negative `n_rows`, zero
    inserted samples, and a `grid` row written with `srtm_skipped=False` — a silently empty
    elevation grid presented as built.

  **Explicitly cleared, recorded so it is not re-raised**: no dynamic code execution anywhere in
  `src/` (no `eval`/`exec`/`pickle`/shell/dynamic import); Lua is regex-parsed, never executed;
  **no archive handling at all**, so no zip-slip surface; no secrets; SQL is not injectable (every
  f-string is a placeholder count or a hardcoded schema literal); the **read-only-against-DCS
  invariant holds on every current path** (`--out` is structurally separate from all nine input
  flags, and no write target derives from a DCS path); `grid_sample` is optimally indexed; the
  sqlite connection is long-lived, per-poll-thread and thread-affine with **no lock serializing the
  tick**; `pyproj` transformers are `@cache`d; and the write path is already fast (`executemany`
  would save 0.23 s of an 82-minute build, measured). `position_uncertainty_m=0.0` for DCS roads is
  *correct* by project invariant, not an instance of the provenance finding.

  **Measurement caveat that matters for ranking**: the performance pass's absolute numbers come from
  a synthetic store 3–12× less clustered than real Syria. **WM-M7's committed 136.8 ms mean / 497.7 ms
  p95 stays authoritative**; read the new figures as ratios. Verifying Stage 4's savings needs a
  `syria-full` rebuild with per-stage timings, which **only the user can run** (execution-boundary
  rule).

  **Milestone completion question** *(the Stage 2 half lapsed with its rejection, 2026-12-03)*: Stage 2 is the item that changes what comes next — until the
  measured error lives in the store, every elevation consumer must choose between trusting the grid
  as exact or hardcoding a constant copied from a research note, and this project has now paid for
  that twice, three weeks apart, in the same gate. Stage 3's index decision also constrains
  [[WM-B8]]: a *finer* fixture grid makes Stage 1's statement count **worse** and destroys the 6.8×
  cell redundancy that makes a cheap per-poll memo work, so **[[WM-B8]] should not land before Stage
  3 is decided.**

## Cleanup 2026-12-02

**Status corrected to open.** Nothing is in flight (no branch or worktree) and Stages 2-5 are unbuilt on `main`; `[~]` / in-progress was wrong. Still valid.

Roadmap/backlog cleanup the user queued 2026-11-29 (*"Done already, mark done"*; *"if it's clear it's no longer valid, mark rejected"*), checked against the code and git history on `main` at `7ae268ba`.

## Cleanup 2026-12-03

**Stage 2 rejected; Stages 3-5 stand** (Stage 4 was rejected later the same day, below)**.** User, 2026-12-03: *"close WM-B3, reject WM-M11 Stage 2. We use DCS for exact terrain height (and other exact terrain data), world model for terrain understanding in more broad sense."* The reason Stage 2 was kept in 2026-10 (*"it protects every other elevation consumer"*) no longer holds: no in-flight body-layer code reads the grid's heights. `_TERRAIN_TOLERANCE_M` stays as it is in the offline line-of-sight test helper. The general rule is now in `world-model/docs/CONVENTIONS.md`.

**Stage 4 rejected; Stages 3 and 5 queued.** User, 2026-12-03, verbatim: *"reject stage 4. Once a terrain model is built, there's seldom need for rebuild. Queue Stages 3 and 5 as suggested"* The suggestion was: Stage 3 as its own small item after `[[BL-B150]]`, with Stage 5 alongside.

Checked against `main` at `a373049c` before queueing (main loop, reading the code, nothing run):
- **Stage 3 stands.** No index on `feature` (`store/schema.py`), and `_EXPANDING_RADII_M` is unchanged (`store/reader.py:29`).
- **Stage 3's "adding it later costs another full rebuild" looks wrong, so it is not rebuild-gated.** Holding the 86 rare features in memory is a code change, and SQLite can `CREATE INDEX` on an existing file. Untested on a real store. **A rebuild is acceptable anyway** (user, 2026-12-03, verbatim: *"Stage 3 and 5 can be planned to require rebuild. It's no big deal to do that when it's needed."*), so the plan needs no migration for existing stores: put the index in the schema and let the next build create it. The user runs the rebuild.
- **Stage 5 stands, four items.** The route check is at `roadnet/routes.py:159` (the entry's `query/routes.py` path is wrong); `check_schema_version` is still called only from `build/pipeline.py:888`; `api/__main__.py:46` still opens the store read-write. `--srtm-grid-spacing-m` validation was not found by a search, not read line by line. The route and spacing fixes take effect only at the next build.
