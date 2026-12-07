### Goal

Fix WM-M11 Stage 3's two query-layer costs on `world-model` (DCS World video game add-on; nothing
here touches real hardware): give `feature` an index on `kind` so `describe_position` stops paying
to prove 86 rare-kind features (ridge/valley/airfield/runway) aren't nearby, and make
`find_place_by_name` match names correctly and fast across scripts and diacritics instead of
decoding every named feature's full geometry to compare a substring.

### Context already settled (read in full before this plan)

- `world-model/ROADMAP/WM-M11.md` — Stage 3's two items (index; rare-kind resident cache) plus the
  2026-12-07 third item (`find_place_by_name` prefilter). **A rebuild is accepted for Stage 3**
  (user, 2026-12-03, verbatim: *"Stage 3 and 5 can be planned to require rebuild. It's no big deal to
  do that when it's needed."*) and **no migration path is wanted** — put the change in the schema,
  bump `SCHEMA_VERSION`, the user runs the rebuild when ready.
- `research/2026-10-05-performance-review.md` findings 2, 4, 5 and `.claude/agent-memory/
  performance-reviewer/project_world_model_query_layer_costs.md` — the measured numbers this plan
  is sized against (quoted inline below). The knowledge graph is not built in this clone; this
  research note and the performance-reviewer's own memory file are the equivalent due-diligence
  source for "has this already been decided."
- **No DCS-internals dependency in this plan** — nothing here touches a DCS file format, the
  scripting API, or anything not already resolved in `research/`. `investigator` was not invoked;
  this is pure SQLite/Python-stdlib-Unicode territory, verified directly (see below) rather than
  needing reconnaissance.

### Decisions Requiring User Input

**U1: Must a query ignore accents/diacritics (e.g. "Gumusler" matching "Gümüşler")?**
**Answered 2026-12-07 (user, relayed via coordinator, verbatim):** *"'Gumusler' must match
'Gümüşler' (ignore accents/diacritics)."* — YES. Design below is accent-insensitive by
construction (`text_fold.fold_name`), not a configurable switch; there is no code path that
restores diacritic-sensitive matching. See "Design: name folding" for exactly what this does and
does not cover (ø/ı/æ/ł/đ get an explicit map; non-Latin scripts — Cyrillic, Arabic — are not and
cannot be covered by any folding scheme, only transliteration, which is out of scope).

No other item below needs the user's own judgment: the FTS5 question the coordinator raised is
answered with a recommendation and reasoning (not escalated — reversible, additive, low risk; see
"Design: find_place_by_name query shape"), and the resident-cache threshold/keying is this role's
own call for the same reason.

### Affected Modules / Files

- `world-model/src/store/schema.py` — `idx_feature_kind` index; `feature.name_ascii TEXT` column;
  `idx_feature_kind_name_ascii` index; `SCHEMA_VERSION` 3 → 4.
- `world-model/src/text_fold.py` (**new**) — `fold_name()`, the single accent-/case-folding
  function shared by build time (`store.writer`) and query time (`query.search`).
- `world-model/src/store/writer.py` — `insert_features` computes `name_ascii` from `feature.name`
  and writes it; no `StoredFeature` dataclass change (derived, not authored — see below).
- `world-model/src/store/reader.py` — `feature_name_ascii_matches()` (new, item 3's SQL prefilter);
  `features_by_ids()` (new, factored out of `features_in_bbox`'s existing fetch-by-id SQL shape,
  reused by `find_place_by_name`'s small match-set fetch); `nearest_feature()` gains an opt-in
  `use_resident_cache: bool = False` parameter plus the `_resident_features`/cache-key machinery
  behind it (item 2).
- `world-model/src/query/search.py` — `find_place_by_name` rewritten to use the new reader
  functions and `text_fold.fold_name`; `_match_confidence` deleted (superseded).
- `world-model/src/query/describe.py` — the four hot per-poll `nearest_feature` calls (`ridge`,
  `valley`, `airfield`, `runway`) pass `use_resident_cache=True`.
- `world-model/tests/test_store_roundtrip.py` — index/column/version assertions.
- `world-model/tests/test_text_fold.py` (**new**) — control-point-style tests against the real
  theatre names in the brief.
- `world-model/tests/test_query_search.py` — non-ASCII fold tests, literal-wildcard test, exact-vs-
  substring confidence under folding.
- `world-model/tests/test_store_reader.py` — resident-cache-agrees-with-SQL-path, threshold bypass,
  file-change invalidation.
- `world-model/tools/benchmark_wm_m11_stage3.py` (**new**) — the before/after measurement script
  for Stage 4, run against `syria-full.sqlite` on the machine that has it.

### Design: name folding

**Casefold, not `.lower()`, plus NFKD-decompose-and-strip-combining-marks, plus five explicit
single-letter substitutions.** Verified directly against the brief's real examples (not asserted):

```
casefold()+NFKD-strip alone:
  'Gümüşler'.casefold() -> NFKD-strip -> 'gumusler'   (ü, ş: precomposed, strip handles them)
  'Vejärvi'              -> 'vejarvi'                  (ä: same)
  'straße'                -> 'strasse'                 (ß: casefold() alone does this, no map needed)
  'İ' (dotted capital I)  -> 'i'                       (casefold -> i + combining dot U+0307,
                                                          which NFKD-strip then removes — no map
                                                          needed, unlike what the trap list implies)
  'å'/'ñ'/'ç'/'ş'/'ğ'/'ö'/'é' -> all fold correctly, no map needed

NOT handled by casefold+NFKD-strip (verified — these are distinct Unicode letters, not
base+combining-mark compositions, so there is nothing for NFKD to decompose):
  'ø'/'Ø' -> stays 'ø'        need explicit map -> 'o'
  'ı' (dotless lowercase i) -> stays 'ı'   need explicit map -> 'i'
  'æ'/'Æ' -> stays 'æ'        need explicit map -> 'ae'
  'ł'/'Ł' -> stays 'ł'        need explicit map -> 'l'
  'đ'/'Đ' -> stays 'đ'        need explicit map -> 'd'
```

So `fold_name()` is: `casefold()` → substitute via a 5-entry map (`{"ø":"o","ı":"i","æ":"ae",
"ł":"l","đ":"d"}`, applied post-casefold so the map's lowercase keys also catch the uppercase
originals) → NFKD-normalize → drop combining-mark characters. Checked against the brief's actual
names: `'Kınık Göleti'` → `'kinik goleti'`, `'Øvre Saltvatnet - Bajimus Suolojávri'` →
`'ovre saltvatnet - bajimus suolojavri'`, and a query `'Gumusler'` is a substring of
`fold_name('Gümüşler Göleti')` — confirmed by direct execution, not inference.

**What this does not cover, stated plainly:** Cyrillic and Arabic names (the Afghanistan/Caucasus/
Kola examples with non-Latin script) cannot match an ASCII query under any folding scheme — folding
normalizes Unicode case/accent variants of the *same* letters, it does not transliterate between
scripts. That needs a transliteration table or library, which is materially more effort for value
this plan has no evidence is needed yet (no reported case of a pilot/mission-author typing a
Cyrillic or Arabic name's romanization that this would be expected to resolve) — not built here; a
real occurrence is the trigger to revisit, not a hypothetical one. Icelandic þ/ð are the same
"distinct letter" category as ø/ł but get no map entry — no current DCS theatre uses them; adding
them later is a one-line, low-risk change.

**Residual risk, named rather than silently left:** `_EXPLICIT_FOLD_MAP` and the algorithm live in
code, but `name_ascii` is *stored*, computed once at build time. Changing the map or the function
later does not retroactively re-fold an existing store's stored values — there is no separate
version counter for this (unlike `build.ingest_osm.CLASSIFIER_VERSION` guarding the OSM cache,
which is a different file). If the fold function ever changes, `SCHEMA_VERSION` must be bumped by
hand to force the rebuild — noted in `text_fold.py`'s own docstring so this isn't rediscovered the
hard way.

**Why `name_ascii` is a derived store column, not a `StoredFeature` dataclass field.** It is 100%
deterministic from `name` (`fold_name(name)`), so `store.writer.insert_features` — already "the one
place every producer's geometry passes through before reaching the database" per its own docstring,
the existing centralization precedent this reuses rather than touching every OSM/DCS-towns/navaid/
airfield producer — computes and writes it directly from the row it is about to insert. No producer
module changes, no `StoredFeature(...)` construction call site (including every existing test
fixture) needs a new field.

### Design: `find_place_by_name` query shape

**The coordinator's framing is right and worth answering precisely: a B-tree index on
`(kind, name_ascii)` serves exact/prefix lookups, not `%substring%` — but substring matching is
exactly what this function is for** (a pilot or mission author names "the dam", not "Tishrin Dam"
character-for-character), so there is no cheaper index-seek path that also returns substring
matches; narrowing is what the index buys here, not turning the search into a point lookup.

**What the index actually buys**: `feature` is a rowid table, so an index on `(kind, name_ascii)`
implicitly carries the rowid in every leaf entry. A query

```sql
SELECT id, name_ascii FROM feature
WHERE kind IN (?,...) AND name_ascii IS NOT NULL AND instr(name_ascii, ?) > 0
```

is answerable entirely from `idx_feature_kind_name_ascii`'s leaf pages — the index already *is*
`(kind, name_ascii, rowid)` — so SQLite never touches the base `feature` table at all for a
non-match. That removes exactly finding 5's dominant cost (`_row_to_feature`'s four `json.loads`
per row, done for **every** non-matching one of ~49k rows) without decoding anything. `instr()`,
not `LIKE`, because it does literal substring search with no wildcard syntax — a query or a stored
name containing a literal `%`/`_`/`\` matches literally, no escaping needed anywhere (`LIKE` would
need caller-side escaping of exactly those three characters; `instr()` sidesteps the question
entirely — tested below).

Both sides of the comparison are pre-folded into the same ASCII-only, already-casefolded space
(`name_ascii` at build time, the query text via the same `fold_name()` at request time), so this is
correct for non-ASCII names without SQLite's `COLLATE NOCASE` ever entering the picture — `NOCASE`
only folds ASCII A–Z, which would silently mis-handle case variation on any non-ASCII name (30–62%
of named rows across the theatres measured this session) had this gone the way the 2026-10-05
review's own suggested mitigation (`name LIKE '%needle%' COLLATE NOCASE`) was phrased. That
suggestion predates this session's diacritic/non-ASCII finding and must not be followed literally.

For the (typically single-digit-to-low-tens) match set, `features_by_ids()` fetches full
`StoredFeature` rows (real `name`, geometry, provenance) by explicit id list — factored out of the
fetch-by-id SQL `features_in_bbox` already runs internally, not a new abstraction invented from
nothing. **Not reused inside `features_in_bbox` itself in this plan** — that function has its own
correctness-critical R*Tree-vs-brute-force test and finding 4's separate, unresolved "too many SQL
variables" risk; folding it into this refactor would mix an untouched risk into this plan's scope.
Flagged as an optional future dedup, not required here.

Confidence: `exact` (1.0) when the matched row's `name_ascii` equals the folded query exactly,
`substring` (0.6) otherwise — computed from values already in hand from the SQL result, no second
Python-side fold. This is a deliberate behaviour change from today's `name.lower() == needle`
(no folding) exact-match rule, and it is what U1's answer requires: a diacritic-insensitive match
("Gumusler" against "Gümüşler") should read as an *exact* match, not merely substring.

**FTS5 (coordinator's question) — recommend against it, not escalated.** The scale here is ~49k
named rows across the largest theatre; a covering-index-restricted `instr()` scan over a narrow
two-column index is already answering exactly the problem this has (JSON-decode avoidance,
ASCII-only comparison), without a new virtual-table/tokenizer/sync-trigger mechanism and without a
dependency on FTS5 being compiled into whichever Python's `sqlite3` build the user's Windows/Mac
cross-machine workflow happens to have (`world-model/CLAUDE.md`'s cross-machine note) — unverified
and a real risk to introduce without need. This is reversible either way (FTS5 can be added later
as a pure addition if the Stage 4 measurement comes back worse than expected), so it is a design
choice made here with reasoning stated, not a `U<n>`.

### Design: resident cache for rare kinds (item 2)

**Mechanism**: `ridge`(12)/`valley`(12)/`airfield`(35)/`runway`(27) hold 86 features theatre-wide
in `syria-full`; `nearest_feature`'s expanding-radius SQL path exhausts all four radii for almost
any position because the R*Tree returns candidates by bbox overlap regardless of kind
(`features_in_bbox` kind-filters *after* the R*Tree stage). Measured: 29.8 ms of a 40.8 ms
`describe_position` call; holding those four layers resident and scanning linearly is **0.296 ms
total, 101×**, one-time load 91 ms for 86 features (`performance-review.md` finding 2, confirmed
directly against `describe.py:719-750`'s four call sites).

**Verified directly (not assumed) before choosing the cache's shape**: `sqlite3.Connection` objects
support neither arbitrary attribute assignment nor `weakref` —

```
conn.foo = 1          -> AttributeError
weakref.ref(conn)     -> TypeError: cannot create weak reference to 'sqlite3.Connection' object
```

— so the cache cannot be hung off the connection object itself, and a plain `dict` keyed by
`id(conn)` is unsafe (a closed connection's id can be reassigned to an unrelated new connection,
which would then silently serve another store's cached features).

**Cache key: `(absolute_db_path, mtime_ns, size_bytes, sorted(kinds))`**, not connection identity.
`absolute_db_path` comes from `PRAGMA database_list`'s `main` row (empty string for an in-memory
`:memory:` connection — treated as "no cache available", falls through to the normal path, never an
error). This is correct because a store file is always rebuilt whole, never patched in place
(`writer.open_for_build`'s own contract) — the file's mtime/size changing is exactly the "this is a
different store now" signal, and it is what makes the cache safe under pytest's own session-long
process when several tests reuse the same `tmp_path` filename across fixtures: a rebuilt file gets a
new key automatically, no stale cross-test data. The one stat() call per lookup is microseconds,
negligible next to the 0.3–7 ms being optimized.

**Gate, not an allowlist**: `_RESIDENT_CACHE_MAX_FEATURES` (2000, matching the review's own "a
couple thousand" framing) is a count threshold, not a hardcoded kind list — any `kinds` combination
whose total count in *this* store is at or under the threshold is cached; a larger one silently
falls through to the existing SQL path, unchanged. `count_features(conn, kinds)` runs once per
distinct cache key (i.e. once per store file per kinds-combination, not once per call) — a cache
hit needs no count check, only the stat()+dict lookup. The resident path then does a plain linear
scan for the true minimum distance within `max_radius_m` (`provenance_geometry` honoured too, for
contract completeness even though no current `use_resident_cache=True` caller sets it) — simpler
than the expanding-radius apparatus, not an approximation of it: holding *everything* resident
removes the reason to step through radii at all.

**Only the four measured kinds get `use_resident_cache=True`** in `describe.py` this stage. The
review also named `junction`/`navaid`/`coastline` as "plausibly" similar scale but did not measure
them — not added here (no silent scope expansion); flipping the flag on at those call sites later,
if a count check on a real store confirms they qualify, is a one-line change per site with no
design change, since the gate is generic.

**Not fixing finding 4** (`features_in_bbox`'s per-candidate-id bind-parameter list, a latent
`SQLITE_LIMIT_VARIABLE_NUMBER` risk at large candidate counts) — out of scope for this plan (not
named in the roadmap's Stage 3 items), though the resident-cache path removes that risk entirely
for the four kinds it covers, as a side effect worth noting, not a claim of having fixed it
generally.

### Co-moving Fields

Not applicable — no phase/mode state machine here.

### Implementation Plan

1. **Schema + fold function.** Add `idx_feature_kind` and `feature.name_ascii TEXT` +
   `idx_feature_kind_name_ascii` to `store/schema.py`'s `_DDL`; bump `SCHEMA_VERSION` to 4 with a
   version-history docstring entry matching the existing style (version 3's own entry). Add
   `src/text_fold.py` with `fold_name()`. Wire `name_ascii = fold_name(feature.name) if
   feature.name is not None else None` into `writer.insert_features`'s existing `INSERT`. Add
   `tests/test_text_fold.py` (the verified examples above, plus the ß/İ no-map-needed cases and a
   Cyrillic/Arabic negative case documenting the script limitation). Extend
   `test_store_roundtrip.py` with an index-presence assertion (`PRAGMA index_list(feature)`
   contains both new index names) and the version bump. No caller-visible behaviour change yet.

2. **`find_place_by_name` rewrite.** Add `feature_name_ascii_matches()` and `features_by_ids()` to
   `store/reader.py`. Rewrite `query/search.py`'s `find_place_by_name` to use them + `fold_name()`;
   delete `_match_confidence`. Extend `test_query_search.py`: positive folding matches (Gümüşler/
   Kınık/Øvre/Vejärvi/straße examples above), a Cyrillic-name negative match (documents the limit),
   a literal `%`/`_` name+query round-trip (proves no escaping is needed), and an exact-vs-substring
   confidence assertion under folding (query folds exactly equal to a diacritic-bearing name →
   1.0). Existing tests (`test_find_place_by_name_case_insensitive_substring` etc.) must keep
   passing unchanged — ASCII behaviour is a strict subset of the new folding and must not regress.

3. **Resident cache for rare kinds.** Add the cache-key/`_resident_features`/gate machinery to
   `store/reader.py`; add `use_resident_cache` to `nearest_feature`. Wire `describe.py`'s
   `ridge`/`valley`/`airfield`/`runway` calls to `use_resident_cache=True`. Extend
   `test_store_reader.py`: a resident-cache-vs-SQL-path agreement test in the same spirit as the
   existing R*Tree-vs-brute-force test (random query points, assert identical `(feature.id,
   distance)` results with the flag on vs. off); a real-threshold-crossing test (insert
   `_RESIDENT_CACHE_MAX_FEATURES + 1` point features of one kind, assert results stay correct, i.e.
   the gate's fallback path is exercised for real, not mocked); a file-change-invalidates-cache test
   (build a store at a path, populate the cache via a call, rebuild a *different* feature set at the
   *same* path, assert the next call sees the new data, not the stale cache — this is the exact
   property the mtime/size key exists to guarantee, so it must be tested directly, not assumed).

4. **Measurement.** Write `tools/benchmark_wm_m11_stage3.py`: times `find_place_by_name` (several
   needles, ASCII and non-ASCII) and `describe_position` at a sample of real positions, before vs.
   after this plan's code, against `syria-full.sqlite`. **Run it on the machine that has that
   store** (not this one — only osm-cache/terrain-cache caches exist here) and record the numbers in
   a dated `research/` note, same as the 2026-10-05 review's own convention. This is the acceptance
   item: the plan's own estimates (low-single-digit ms for the `find_place_by_name` prefilter,
   101× / 0.296 ms for the resident cache) are expectations grounded in the mechanism, not a
   measured result on the real store, and must not be reported as done until measured.

### Risks & Unknowns

- **Non-Latin scripts stay unmatched by ASCII queries** — stated as a known, accepted limitation
  (see "Design: name folding"), not a defect; revisit only if a real case appears.
- **`_EXPLICIT_FOLD_MAP` changes don't retroactively re-fold a built store** — no version counter
  for this specific content; a future map change needs a manual `SCHEMA_VERSION` bump, documented
  in `text_fold.py` so it isn't rediscovered the hard way.
- **Finding 4 (`features_in_bbox`'s bind-parameter-per-id list) is not fixed here** — unrelated to
  this plan's three items; the resident-cache path removes it for the four kinds it covers as a
  side effect only.
- **The Stage 4 benchmark cannot run from this worktree** — no `*-full.sqlite` store exists on this
  machine (confirmed: only `osm-cache`/`terrain-cache` caches are present). The plan's performance
  expectations are mechanism-grounded, not yet measured against the real store.
- **`idx_feature_kind_name_ascii` covering-index-scan claim should be confirmed with `EXPLAIN QUERY
  PLAN`** on the real store as part of Stage 4, the same way the 2026-10-05 review itself verified
  the simpler `(kind, id)` index's plan shape — do not assume the planner chose the index without
  checking.

### Second-order effect

`[[WM-B8]]` was REJECTED 2026-10-16, so nothing is unblocked here (main-loop correction 2026-12-07). Body-layer's `belief/tools.py` also calls `find_place_by_name`, so accent-insensitive matching reaches Petrovich's place lookup too — a gain, not a contract change. No other milestone is narrowed or
complicated: `find_place_by_name`'s external contract (`PlaceMatch` shape, HTTP response shape in
`api/server.py`) is unchanged, so mission-interpreter's `world_model_client` needs no change.


## U2 — existing probe stores and the SCHEMA_VERSION 3→4 bump (decided 2026-12-07)

The bump makes every existing `<region>-probe.sqlite` fail `check_probe_paired_with_base` against a rebuilt base store; `describe_position` then falls back to base-only elevation/surface_type. Asked: keep probe data via a separate pairing version, or accept. **User: "Orphan them, it's fine."** Built as is; no separate pairing version.

## U3 — drop item 2, the resident cache (decided 2026-12-08)

Measured on syria (migrated v4 copy): ridge/valley hold ~235k each since WM-M10, so the 2,000-row gate excludes them; only airfield/runway go resident, saving ~3.6 ms of ~50 ms per `describe_position`. Asked keep vs drop; **user: drop it (recommended)**. Remove `use_resident_cache`, `_resident_cache*`, `_RESIDENT_CACHE_MAX_FEATURES`, their tests and the `describe.py` wiring; keep `idx_feature_kind` (item 1) and item 3. The road cost (~40 ms) is filed as `[[WM-B17]]`.
