# RC-3 review 4 — batch since the last approved review (`f15592fa..452917fe`)

Video game add-on context: `raster-chart-viewer/` is a LAN web page showing DCS World's own
RasterCharts; nothing reviewed here touches real hardware or real-world systems.

Branch `feature/rc3-chart-measuring`, expected tip `452917fe`. HEAD on entry was `868db5a3`
(merge commit, unrelated feature), a strict ancestor of `452917fe`, tree clean — fast-forwarded
with `git merge --ff-only 452917fe`; HEAD is now `452917fe`.

This review covers everything accepted since `review-3.md` (f15592fa, "RC-3 third pass APPROVED")
and the user's own live acceptance of the ruler:

1. **C6 removed** (`7a096c8a`) — end-handle circles scale with the chart; the screen-px floor is
   gone, per live feedback ("the yellow 'drag here' circles... must scale with zoom, they are
   part of the ruler").
2. **U26** (`cafea656`) — default ruler 10 km, minor tick 500 m, major tick 1 km, replacing U21's
   200 km/20 km first cut.
3. **Mac touchpad wheel-pan** (`4014c30a`, `c9d5a001`, new `static/wheel-pan.js`) — a two-finger
   touchpad scroll pans the chart; pinch and an ordinary mouse wheel still zoom.
4. **U27** (`30717f14`, `3d4b09d2`, `d189b675`) — `static/tools-config.json`, a user-edited file
   listing rulers; the first entry's length/major/minor ticks are used, with a validated fallback
   to U26's built-in default.
5. **Km numbers at major ticks** (`452917fe`) — scale with the ruler, hidden below 6 screen px.

## What was checked

- **Correctness, by hand**: tick/major-tick arithmetic at 32 m/px (dyadic chart-px values,
  verified exact for the shipped 10 km/500 m/1 km spec and for the general `majorStepChartPx`
  tolerance test); `rulerSpecFromConfig`'s validation bounds and fallback path; persisted-ruler
  loading across this batch's constant changes (a stored `lengthPx` from an earlier build is kept
  if finite/positive, matching the plan's own "a ruler saved before this change keeps its stored
  length"; width/handle radii are never persisted, so they pick up the new constants
  automatically with no migration needed); the wheel-pan heuristic and its 250 ms latch, traced
  against `looksLikeTouchpadSample`'s five ordered cases; and that `wheel-pan.js`'s listener
  (`wheel` events) cannot collide with `chart-tools.js`'s pointer listeners (different event
  types) regardless of capture order.
- **The ledger script** (`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring`)
  returned nothing — this plan's decision headings (`## User decisions (2026-12-08)`, `##
  2026-12-08 (second amendment): ...`) are not the canonical heading string the script anchors on
  (a known gap, see `.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_non_canonical_
  heading_phrase.md`), so **I read the plan's U/C items by hand** instead: U26 and U27 as built
  match their plan text verbatim (lengths, bounds — minor ≥ 50 m, minor ≤ major ≤ length ≤
  2,000 km, ≤ 4,000 ticks — all present in `rulerSpecFromConfig`/`buildTickList`); C5/C6 are
  correctly marked superseded in "Chosen first cuts"; the "numbers at major ticks" item has no
  `U<n>`/`C<n>` id (it is a same-day direct feedback item, not a plan amendment) but was
  previously named only in "Out of scope" as deferred to [[RC-B3]] — see required fix 2 below.
- **Tests**: `node --test tests/js/*.test.mjs` from `raster-chart-viewer/` — **90/90 pass**.
  `ruff format --check src tests`, `ruff check src tests`, `mypy src` (strict),
  `pytest tests -q` — all pass (55 passed); no Python file is touched by this batch, run anyway
  per the subproject's own verification rule.
- **Stale docs**: `raster-chart-viewer/CLAUDE.md`'s Structure/Testing sections (required fix 1,
  now fixed in this review's own commit), `plans/rc3-chart-measuring/plan.md`'s "Out of scope" and
  "Risks & Unknowns" sections (required fix 2 and an optional item, both fixed), and
  `raster-chart-viewer/ROADMAP/RC-B3.md` (optional, fixed).
- **`implementation.md`**: did not cover this batch's four non-wheel-pan commits at all (the
  "Fourth pass" section only covers wheel-pan, which — unlike the other three — was built through
  a pass that did touch this file). Backfilled as a new "Fifth pass" section in this review's own
  commit, written from the commits and the acceptance doc, marked as Reviewer-authored.
- **Git hygiene**: `git status --porcelain` clean before and after this review's own doc fixes;
  `tools-config.json` is tracked, not `.gitignore`d (`git check-ignore` confirms); no debug code,
  no `TODO`/`FIXME` added.

## Required Fixes

All three applied directly in this review's own commit (doc-only; no behaviour change).

- **`raster-chart-viewer/CLAUDE.md` never mentioned the new `static/wheel-pan.js` module or
  `tests/js/wheel-pan.test.mjs`**, despite `wheel-pan.js` following exactly the two-layer
  (pure-core/DOM-wiring) pattern this file explicitly calls out by name for `drawing.js`,
  `chart-tools.js` and `ruler.js` — both in the "Testing" exception bullet and in the `static/`/
  `tests/` file listings under "Structure". A reader using this file as the authority on which
  modules have a no-DOM pure core (and therefore need no manual browser check for that part) would
  not learn `wheel-pan.js` is one of them. Fixed: added to both bullets and both file listings.
- **`plans/rc3-chart-measuring/plan.md`'s "Out of scope" section still read "whether the ruler's
  ticks get labels back... flagged by the user as needing visual testing first"**, deferred to
  [[RC-B3]] — but km numbers at major ticks were built in this exact batch (`452917fe`, direct
  user instruction, "draw numbers at major ticks"), the same thing that line describes as not yet
  done. Every other reversed "Out of scope"/"Chosen first cuts" line in this plan (U21→U26,
  C5→U26, C6→removed) got the `~~superseded~~` treatment; this one hadn't, so the plan read as if
  labels were still open. Fixed with the same strikethrough convention, and a pointer so RC-B3's
  own remaining scope (material/shadow/texture) is clear.

## Optional Refinements

- **`ruler.js`'s `draw()` calls `core.buildTickList(...)` twice per frame** — once to draw the
  tick marks, once (inside the label-visibility branch) to place the numbers — recomputing the
  same array both times. Harmless at the shipped 21-tick default; worth collapsing to one call
  reused for both loops before a user configures a ruler near `RULER_MAX_TICKS` (4,000), which
  would double real per-frame cost for no reason.
- **Major-tick labels are drawn `textAlign: "center"` at the tick's own x.** For the 0-km and
  far-end major ticks that centers the glyph over the ruler's edge/handle, so roughly half the
  number's width draws outside the ruler body. Likely fine (the plan already flags the ruler's
  look as needing visual testing, and the two end-handle circles are drawn first for exactly this
  readability reason) but worth a specific look during the live pass alongside the existing C6/
  width questions, especially at the 10 km default's narrow 48 chart-px width.
- `plans/rc3-chart-measuring/plan.md`'s "Risks & Unknowns" C6 bullet and `raster-chart-viewer/
  ROADMAP/RC-B3.md`'s numbers-already-shipped note were both stale/missing in the same way as the
  two required fixes above, just lower-consequence (a risk note describing a removed mechanism; a
  backlog entry that could cause redundant future planning, not an undelivered promise). Fixed in
  this review's own commit alongside the required fixes, since both were one-line changes already
  in hand while reading the same sections.
- Carried forward, unaffected by this batch, not re-litigated here: the still-open
  `project_rc3_glass_tool_vs_drawing_multitouch_gap` and
  `project_rc3_nonprimary_button_guard_scoping_mismatch` reviewer-memory items (neither touches
  `ruler.js`'s or `wheel-pan.js`'s changed lines) — both remain optional, flagged for live
  acceptance, not required here.

## Verdict

APPROVED WITH MINOR FIXES — the two required fixes are documentation-only (the diff behind them
was already correct, tested, and live-accepted by the user); both are applied in this review's own
commit, so nothing is left outstanding for this batch.

**What the pilot/tester needs to know:** no new live-test item beyond what's already in the
acceptance doc for this batch (end-handle scaling, the 10 km default, the touchpad pan, the config
file, and the new km numbers) — all were already individually live-tested per the task brief.
Branch to fly/inspect: `feature/rc3-chart-measuring`.

## Review Confidence

Full read of the diff (`git diff f15592fa..452917fe`) for all five items, the three prior reviews
and their still-open memory items, the full acceptance doc, and the relevant sections of
`plan.md` by hand (the ledger script could not be used, see above). Not independently re-derived:
the 32 m/px scale constant itself (measured and already validated in
`raster-chart-viewer/research/2026-12-08-chart-scale-mgrs.md`, unaffected by this batch) and the
pre-existing `chart-tools.js`/`drawing.js` pointer-arbitration mechanics (untouched by this batch
except the one-line `redraw()` addition, which was traced).
