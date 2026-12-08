### Performance Review

Batch: WM-M11 Stage 3 (all four stages, including the U3 resident-cache removal) ·
`a5073874`..`d68d93b4` (`feature/wm-m11-stage3`)

Petrobrain is a DCS World video game add-on; nothing reviewed here touches real hardware.

### Method

Worked from a `git archive d68d93b4` snapshot (this worktree's own `main` predates the branch).
Ran everything against the **real, full-theatre stores** on this machine
(`/home/sg/dcs-petrobrain-world-models/{syria,caucasus,kola,afghanistan}-full.sqlite`, schema v3,
read-only — never written to), copying to scratch and migrating a copy to v4 where a v4 shape was
needed. Afghanistan (836,586 features, 677 MB) is the largest store and is what the "largest
store" instruction below measures against. All numbers below are measured on this machine, not
estimated; where I used a synthetic micro-benchmark (the build-time isolation test) I say so and
why the isolation is still representative.

### Findings

#### `name_ascii` + two new indexes — build-time marginal cost

- **Location:** `store/schema.py`'s `_DDL` (both `CREATE INDEX` statements run *before* any
  `feature` row is inserted, so they are maintained incrementally during the whole build, not
  built in bulk afterward) + `store/writer.py:insert_features`'s per-row `fold_name` call.
- **Risk:** whole-theatre build time must stay practical (CLAUDE.md: M5 in minutes, M7 scaling
  linearly). Measured the marginal cost in isolation: re-inserting the same 836,586 real
  Afghanistan feature rows into a fresh in-process store, once with the v3-shaped `feature` table
  (no `name_ascii`, no new indexes) and once with the v4 shape, both from identical pre-serialized
  JSON (isolates the schema delta from unrelated writer overhead — bbox math, R*Tree insert,
  per-row `json.dumps`, which are unaffected by this stage and present in both legs):
  - v3 shape: 2.811 s · v4 shape: 7.002 s → **+4.19 s marginal, +149 %** on the feature-table insert
    alone.
  - Index storage: **+33.6 MB, +6.69 %** of the feature-table-only file size.
  This sounds large as a percentage, but the real full-theatre build this inserts into is **~82
  minutes** (`research/2026-10-05-afghanistan-theatre-build.md`; confirmed already in this role's
  own memory, `project_world_model_build_stage_shares.md` — terrain semantics 54 %, junctions
  36 %). +4.19 s against 4,920 s is **0.085 %**. Even the whole isolated feature-insert leg (7.0 s)
  is a rounding error next to the two stages (terrain, junctions) that are 90 % of the build.
- **Action:** **NONE.** Measured, not assumed — the project's own "measure n before scaling"
  lesson applies here in the other direction: a 149 % *relative* cost on one component is not
  credible evidence of a budget violation without the denominator, and the denominator kills it.

#### `idx_feature_kind`'s real beneficiary is build-time, not the per-poll path its own docstring names

- **Location:** `store/schema.py`'s version-4 docstring claims this index exists "since
  `nearest_feature`'s kind-filtered candidate search had no index to narrow by `kind` at all."
- **Risk assessed, not found:** `EXPLAIN QUERY PLAN` on the actual query `features_in_bbox` runs
  (the one `nearest_feature` uses for every `describe_position` call — the per-poll path) shows
  `SEARCH feature USING INTEGER PRIMARY KEY (rowid=?)`: it leads with `id IN (R*Tree candidates)`,
  so `idx_feature_kind` is never touched there, confirmed directly on the real store. The index's
  actual, confirmed beneficiary is `all_features(conn, ["road"])` / `count_features(conn, [...])`
  (`EXPLAIN QUERY PLAN` → `SEARCH feature USING INDEX idx_feature_kind (kind=?)`), both build-time
  calls (`build/ingest_junctions.py`, once per build, for the `roads_scanned` stat and the
  junction-ingest re-read). The docstring's stated rationale is stale: it describes the resident
  cache's original `count_features`-gated design (U3 dropped that cache), not what the index
  actually serves post-U3.
- **Action:** **NONE** — not a cost or regression, the index already exists and is already priced
  into the build-time finding above; it simply doesn't do what its own comment says it does. Worth
  a one-line docstring correction next time that file is touched; not worth a review cycle on its
  own.

#### `find_place_by_name` — unbounded decode of the matched set (not the non-match set)

- **Location:** `query/search.py:find_place_by_name` → `store/reader.py:features_by_ids`.
- **Risk:** the plan's own benchmark (`research/2026-12-07-wm-m11-stage3-benchmark.md`) measured
  realistic needles ("dam", "Homs", "latakia", ...) at 1.8–5.2 ms after this stage — those match
  single digits to low tens of rows, as the plan assumed. I specifically tried the case the task
  asked about: a very short needle.
  - Afghanistan (migrated v4 copy), needle `"a"`, default `PLACE_KINDS`: SQL prefilter
    (`feature_name_ascii_matches`) returns **22,111 matches in ~18 ms** — the covering-index design
    works exactly as intended for *finding* matches, confirmed by `EXPLAIN QUERY PLAN` in
    `review.md` already (`SEARCH ... USING COVERING INDEX idx_feature_kind_name_ascii`). But the
    full `find_place_by_name` call (prefilter + `features_by_ids` decode of all 22,111 matched
    rows' geometry/tags/provenance/confidence JSON) takes **505 ms**.
  - Same needle with all 10 real kinds the store has (the HTTP endpoint accepts an arbitrary
    `kinds` CSV with no validation against `PLACE_KINDS` — `api/server.py:198–201`, so a caller
    *can* do this): **25,306 matches, 774 ms**.
  - This reproduces from ordinary short input, no adversarial intent needed — a one- or
    two-character typo into the crew `find_place` tool (`body-layer/src/belief/tools.py`) or
    mission-interpreter's HTTP client hits it.
  - I also re-tested the bind-parameter-count risk the plan names as unresolved and explicitly
    deferred for the sibling function `features_in_bbox` ("a separate, unresolved bind-parameter-
    count risk at large candidate counts") — `features_by_ids` is new code with the identical
    `WHERE id IN (...)` shape, so it inherits the same question. **Tested directly on this
    machine** (not asserted from the textbook `SQLITE_LIMIT_VARIABLE_NUMBER = 32766` figure):
    `sqlite3.OperationalError: too many SQL variables` first appears somewhere between 250,000 and
    500,000 bound parameters on this build. Real worst-case match counts measured across all four
    theatres: 27,180 (Syria, `PLACE_KINDS`), 31,393 (Afghanistan, all kinds combined) — **11–13 %**
    of the lower bound. This is consistent with this role's existing memory
    (`project_world_model_query_layer_costs.md`: "this Mac build reports 250,000") now confirmed on
    a second (this, Linux/WSL) machine. **Not a credible crash risk at current or realistically
    near-future (multi-theatre) scale** — correcting my own first assumption, since 32,766 would
    have put Syria at 83 % and Afghanistan-all-kinds at 96 % of the limit; the measured real limit
    is 8–16× higher than that.
- **Why this is not the per-poll path:** confirmed `find_place` (`belief/tools.py:783`) is a
  request-driven crew tool, invoked when the pilot/mission-interpreter asks "where is X," not
  called every poll tick — unlike `describe_position`'s road lookup (already filed `WM-B17` by this
  same plan's benchmark, correctly out of scope for this diff).
- **Action: MONITOR, not required now.** The decode cost is real and measured, but: (a) it only
  manifests on pathological short/common needles, not the realistic place-name queries the plan
  was sized against and the benchmark confirms are fast; (b) it is request-driven, not hot-path,
  and this phase carries no hard real-time budget (CLAUDE.md); (c) the crash risk I went in
  checking for turned out not to be credible once actually measured. If this becomes a felt
  problem (the "find place" tool answers "a" or similarly short/common text in a real session, and
  500–800 ms is noticeable in that dialogue), the cheap fix is a `LIMIT` on the SQL prefilter (or a
  post-prefilter cap before `features_by_ids`) — sort is already exact-match-first, so capping
  before decode loses only overflow substring matches nobody could usefully act on. Worth a
  backlog entry in the same style as `WM-B17` if the user wants it tracked; not a required fix for
  this batch.

#### U3 (resident cache removal) and the road-lookup cost (`WM-B17`)

Both already correctly handled before this review reached them: the resident cache was measured
stale (ridge/valley grew to ~235k rows each since WM-M10, above its own 2,000-row gate) and dropped
by user direction before implementation finished — the "measure first" habit this role would
otherwise have had to ask for was already followed. The road-lookup cost the same benchmark
surfaced (~40 ms of ~50 ms per `describe_position`, on body-layer's per-poll path via
`CalloutScheduler.tick`) is filed as `WM-B17` and is out of this diff's scope (Stage 3 never
touches `nearest_road`/`.routes` decoding). No action from this review on either.

### Verdict

APPROVED — MONITOR

One credible, measured, non-blocking risk to track (`find_place_by_name`'s unbounded decode under
short/common needles — see above); everything else measured clean or negligible against the real
full-theatre build/query baselines on this machine.
