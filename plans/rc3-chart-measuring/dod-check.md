# DoD Check: RC-3 — ruler stage

Video game add-on context: `raster-chart-viewer/` is a single-user LAN web page showing DCS
World's own RasterCharts; nothing checked here touches real hardware or real-world systems.

**Scope of this verdict: `fd37c99b`, the exact tip named in the dispatch, on branch
`feature/rc3-chart-measuring`.** This covers the ruler stage only — the snap-to-ruler, harppi and
compass-rose stages of RC-3 are later work and are not part of this check or this merge.

## Branch state at entry

`git rev-parse HEAD` on entry: `868db5a3` (a merge commit, unrelated prior feature), a strict
ancestor of `fd37c99b`; tree clean. `feature/rc3-chart-measuring` was checked out elsewhere
(`/home/sg/Code/DCS-petrobrain-rc3-measuring`), so per the dispatch's own fallback order a
`git archive fd37c99b | tar -x` snapshot was used first for reading the plan/reviews and the
first round of checks. **`git merge --ff-only fd37c99b` then succeeded directly in this worktree**
(merging the commit object does not require checking out the branch elsewhere, only the branch
name itself is exclusive to one worktree) — HEAD is now `fd37c99b`, tree clean, and every check
below was re-run a second time directly against this real tree, not just the snapshot.

## Checks run (full suite, at `fd37c99b`, this worktree)

Run from `raster-chart-viewer/`, using the main checkout's venv by absolute path since this
worktree has no `raster-chart-viewer/.venv` of its own:

```
/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python -m ruff format --check src tests
  -> 19 files already formatted
/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python -m ruff check src tests
  -> All checks passed!
cd raster-chart-viewer && /home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python -m mypy src
  -> Success: no issues found in 9 source files
/home/sg/Code/DCS-petrobrain/raster-chart-viewer/.venv/bin/python -m pytest tests -q
  -> 55 passed in 14.87s
node --check static/chart-tools.js static/ruler.js static/drawing.js static/wheel-pan.js
  -> all OK (exit 0 on each)
node --check <extracted inline <script> block of static/index.html>
  -> OK (exit 0)
node --test tests/js/*.test.mjs
  -> 1..90 / # pass 90 / # fail 0
```

No `pytest-xdist` in this venv (`pip show pytest-xdist` -> not found), so `pytest` ran serially,
not via `-n auto`; this subproject has zero `slow`-marked tests (`grep -rn
"pytest.mark.slow"` over `tests/` -> no hits), so a serial run of `tests -q` **is** the full suite
here — there is nothing a `--full` flag would additionally include. Matches the figures in
`review-3.md` (55/55, 69/69 at an earlier tip) and `review-4.md` (55/55, 90/90 at `452917fe`)
exactly, re-run independently rather than taken from either review.

Git hygiene: `git status --porcelain` clean before and after (both at the pre-merge `868db5a3` and
post-merge `fd37c99b`); `git diff --name-status main..fd37c99b -- raster-chart-viewer` shows no
`.png`/`.jpg`/`.jpeg`/`.tif`/`.tiff`/`.webp` file (chart tiles belong to Eagle Dynamics, never
committed); `git check-ignore -v raster-chart-viewer/static/tools-config.json` exits 1 (tracked,
not `.gitignore`d, confirming security-review.md's own claim); no `console.log`/`console.debug`/
`TODO`/`FIXME`/`XXX`/`throw` anywhere in the touched JS (`grep` over `chart-tools.js`, `ruler.js`,
`drawing.js`, `wheel-pan.js`, `index.html` -> no hits); no surviving "glass" language outside
historical comments explaining the renamed module's own history (`grep -rn glass static tests/js`
-> three comment lines in `chart-tools.js`/`ruler.js`/`chart-tools.test.mjs`, all explicitly
narrating the abandoned model for a future reader, none live code).

## Performance review's NOW item — verified fixed, by hand, in the code

`performance-review.md` flagged one NOW item: `ruler.js`'s `draw()` called
`core.buildTickList(...)` twice per frame (once for ticks, once for labels) with identical
arguments. `git show fd37c99b -- raster-chart-viewer/static/ruler.js` is exactly this fix: the
call is now made once (`ruler.js:428`, `var ticks = core.buildTickList(...)`) and both the
tick-mark loop and the label loop (`ticks.forEach(...)`, twice) reuse that one array — confirmed
by reading the file directly, not by trusting the commit message. `grep -n buildTickList
static/ruler.js` shows exactly one call site inside `draw`. `fd37c99b`'s own commit message names
this as "the performance review NOW item," and the diff matches the review's own suggested
mitigation character-for-character.

## Security — APPROVED, no required fixes

`security-review.md`: APPROVED. Server-side `server.py` is byte-for-byte unchanged on this branch
(confirmed again here: `git diff main...fd37c99b -- raster-chart-viewer/src/` -> no output); the
only new server-exposed file (`tools-config.json`) goes through the pre-existing, already-
contained static-file path. Every client-side untrusted-input boundary this feature adds
(sessionStorage round-trip for tools and for layers, the user-edited `tools-config.json`) is
finite-checked and defensively parsed, with no `Object.assign`/spread merge anywhere (no
prototype-pollution precondition) and a capped loop bound on the one config/storage-derived
iteration count (`RULER_MAX_TICKS`, checked twice). Nothing filed to a backlog as a result.

## Reviewer findings — all addressed

Three review passes on this plan, all read in full:

- **`review.md`** (first build, screen-anchored/"glass" ruler) — APPROVED WITH MINOR FIXES, one
  required fix: expose the ruler's edge line so the later snap-to-ruler stage needs nothing more
  from it. **Addressed**: `engravedEdgeLine(center, lengthPx, widthPx, angleDeg)` is exported at
  module level in the current `ruler.js`, confirmed present; `review-3.md` independently confirmed
  this too. (The first build itself was wholly superseded by the chart-anchored rewrite below —
  the fix survived the rewrite because it lives in a geometry helper that was reused, not rebuilt.)
- **`review-3.md`** (third build, chart-anchored tools/200 km ruler/instances/persistence/layers/
  right-click hand) — APPROVED, no required fixes. Optional refinements (no automated test for
  `chart-tools.js`'s `parseTools`, a carried-forward narrow multitouch gap, a pen-barrel-button
  guard-scoping inconsistency between `drawing.js` and `chart-tools.js`) are all genuinely optional
  per that review's own verdict — none blocks merge, and none has an accepted-decision citation
  that would make it required. Not re-litigated here.
- **`review-4.md`** (batch since review-3: C6 removed, U26 default ruler, Mac touchpad wheel-pan,
  U27 tools-config.json, km numbers at major ticks) — APPROVED WITH MINOR FIXES, two required
  fixes, both documentation-only and **both applied in that review's own commit** (confirmed:
  `raster-chart-viewer/CLAUDE.md` now names `wheel-pan.js` in both the Testing exception bullet and
  the Structure file listings; `plan.md`'s "Out of scope" section no longer reads as if major-tick
  labels were still undecided). Nothing left outstanding from this review.

## Accepted-decisions ledger — by hand (script returns nothing, known gap)

`.claude/scripts/accepted-items-ledger.sh plans/rc3-chart-measuring` printed nothing, for the same
reason `review-3.md` and `review-4.md` both already recorded: this plan's decisions live under
`## User decisions (2026-12-08)` and `## 2026-12-08 (second amendment): tools on the map, not on a
glass — the glass metaphor abandoned`, neither of which contains the script's literal anchor
string `decisions requiring user input`. This is the same recurring category tracked in
`.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_non_canonical_heading_phrase.md`
(now updated with this as its fifth/sixth occurrence — see the Process signal note at the end of
this report). Ledgered by hand instead, re-tracing the plan and both reviews' own hand-ledgers
rather than trusting either blindly:

| ID | Status |
|---|---|
| U1 (32m tier only) | Built. Tier-gating confirmed (`kindEnabled`, per-kind not per-instance). |
| U2 (scale correct is the requirement; no north) | Built. No north/bearing computation anywhere. |
| U3 (ruler first) | Built. Dividers/compass rose deferred — see "Out of scope" below. |
| U4 (km only) | Built. No other unit anywhere in `ruler.js`. |
| U5 (no on-screen readout) | Built. No numeric distance readout; only the engraved tick scale. |
| U6 (one ruler, no stored position) | Superseded by U22/U23 — multiple instances, persisted. |
| U7 (instrument model now, look later) | Built now; full look-and-feel deferred to `[[RC-B3]]`. |
| U8 (fixed screen size; km scale changes with zoom) | Superseded by U20/U21, reinstated in substance (chart-fixed, scales with zoom like a stroke). |
| U9 (drag anywhere moves, never rotates) | Built, confirmed by `review-3.md` at the code level. |
| U10 (wheel rotates 1°/event with momentum) | Superseded by U18 — wheel rotation removed entirely. |
| U11 (two-finger twist rotates) | Superseded by U18 — removed entirely. |
| U12 (map itself never rotates) | Built. No `setRotation` call anywhere (confirmed by `review-3.md` against the vendored OSD source). |
| U13 (ruler lies on the glass, screen space) | Superseded by U20 — the whole glass model abandoned. |
| U14 (rotates about centre point) | Superseded by U19 — rotates about the other end instead. |
| U15 (length 60% of viewer width) | Superseded by U21/C5, then U26. |
| U16 (wheel-only momentum) | Superseded by U18/U19 — removed with the rest of wheel rotation. |
| U17 (ruler/harppi/rose all out together; list-based hit-testing) | Built for the mechanism (`chart-tools.js`'s registry is a list of instances, hit-tested uniformly). The harppi and compass rose *themselves* are not built — correctly out of scope for this stage, tracked as the next two stages of this milestone. |
| U18 (no wheel rotation/two-finger twist, any tool) | Built. No `"wheel"` listener in `chart-tools.js`/`ruler.js`; a second pointer always abandons the gesture (`grep` confirms no twist/momentum code remains). |
| U19 (end-handle rotation about the other end) | Built and hand-verified at two zoom extremes by `review-3.md` (handle-radius arithmetic). |
| U20 (tools on the chart, chart px) | Built. `center`/`angleDeg`/`lengthPx` are chart px throughout; painted via the viewport's own chart→screen projection. |
| U21 (200 km fixed, tick every 20 km) | Superseded by U26 — 10 km default now ships; a ruler saved before the change keeps its stored length. |
| U22 (multiple instances, add/remove by hand, last-touched-on-top) | Built: `addInstance`/`removeInstance`/`clearAll`, `moveToEnd` on grab. |
| U23/C9 (survives reload, terrain-keyed) | Built: `petrobrain-rc3-tools:<terrainKey>`, defensive parse (malformed entry dropped, never thrown). |
| U24 (drawing layers) | Built: `{layers, activeLayerId}`, Undo/Clear scoped to the active layer, hidden layer fully skipped on redraw, tools always above every layer, legacy-array migration present and tested. |
| U25/C10 (right-click selects hand, native menu suppressed) | Built and independently re-derived against the vendored OSD 4.1.1 minified source by `review-3.md` (bubble-phase `contextmenu` is sufficient). |
| U26 (default ruler: 10 km / 500 m minor / 1 km major) | Built, confirmed by `review-4.md`'s own by-hand arithmetic at 32 m/px. |
| U27 (tools-config.json) | Built and security-reviewed: finite-checked, bounded (`RULER_MAX_LENGTH_KM`, `RULER_MIN_TICK_KM`, `RULER_MAX_TICKS`), falls back to the U26 default with a `console.warn` on anything invalid. |
| C1–C3 (first-cut length/engraving) | Superseded, in order, by U8/U20, then U21, then U26 — the plan's own strikethrough trail. |
| C4 (semi-transparent body) | Stands, built — confirmed `rgba(255, 250, 225, 0.55)` fill in `ruler.js`'s `draw()`. |
| C5 (150 chart-px width) | Superseded by U26 (48 chart-px width for the 10 km default). |
| C6 (14 px screen-px handle-radius floor) | Removed (`7a096c8a`), per live feedback that the handles must scale with the chart like the rest of the ruler — confirmed no floor logic remains. |
| C7 (canvas + projection, not DOM + CSS transform) | Built. One `#tools-overlay` canvas, DOM-sibling of `#draw-overlay`, after it in document order. |
| C8 (rename `glass-tools.js` → `chart-tools.js`) | Built. No surviving "glass" identifier anywhere in live code (only explanatory history comments). |
| C11 (minimal layer-list UI) | Built: add/select/hide only, no rename/delete/reorder — matches "UI refined later." |
| *(no ID)* Mac touchpad two-finger scroll pans, not zooms | Built (`wheel-pan.js`), 2026-12-09 feedback, security- and performance-reviewed, documented in `raster-chart-viewer/CLAUDE.md` after `review-4.md`'s required fix. |
| *(no ID)* Km numbers at major ticks | Built (`452917fe`), 2026-12-09 direct instruction; `plan.md`'s "Out of scope" section corrected by `review-4.md`'s required fix to stop reading as if still undecided. |

**Snap-to-ruler, harppi, compass rose** — all explicitly out of scope for this merge, per the task
brief and per `plan.md`'s own "Out of scope"/"Effect on the harppi and compass-rose specs"
sections. `snap-spec.md` is fully specified and user-answered (2026-12-09) but **not built** —
correctly deferred to the next stage, not silently dropped: it is named as the next step on the
roadmap entry (below).

## Scope & correctness

- Implementation matches `plan.md` — traced item-by-item above, consistent with all three reviews.
- No unplanned scope added silently — every reversal/addition in the plan carries the
  `~~superseded by...~~` convention or a dated "(user, <date>)" attribution; nothing in the diff
  lacks a decision trail.
- No CLAUDE.md invariant violated: module independence holds (`raster-chart-viewer` imports
  nothing from any other subproject); "Sane values, always" is explicitly addressed in `plan.md`'s
  own "Scale" section (finite position/angle/length, normalised angles, a degenerate/zoom-zero
  state draws nothing rather than NaN) and confirmed in code (`isFiniteNumber` guards throughout,
  `screenPxPerChartPx()` checked before use in `ruler.js:402-405`); this feature has no Petrovich
  behaviour dependency, so the aircraft-control/perception invariants do not apply (as the plan's
  own "Alignment roles skipped" note states, matching RC-1/RC-2 precedent).
- All new files staged: confirmed via `git status --porcelain` clean at `fd37c99b` in the real
  (non-snapshot) worktree, both before and after this report's own commit.

## Testing

- Core logic (tick-list construction, handle-radius floor arithmetic, rotate-about-the-other-end
  geometry, instance add/remove/z-order, persistence parse/migration for both tools and layers, the
  touchpad-vs-mouse-wheel classification heuristic) is covered by `tests/js/*.test.mjs` — 90 tests,
  all meaningful assertions on pure-core functions (not decorative: e.g. the C6-era handle-radius
  floor tests were removed along with the floor itself, rather than left passing against dead
  code — confirmed by `grep` finding no floor logic and no orphaned test for it).
- No existing test was broken: `pytest` 55/55, `node --test` 90/90, both matching the counts both
  reviews independently reported at their own tips.
- One acknowledged, non-blocking coverage gap: `chart-tools.js`'s own `parseTools`/`serializeTools`
  has no dedicated test (unlike `drawing.js`'s `parseStore`), because it lives inside a
  DOM-guarded closure. `review-3.md` hand-traced it against the same malformed-input cases
  `parseStore` is tested for and found it correct; flagged there as optional, not required, and not
  re-litigated here.

## Documentation

- Reviewer findings: all addressed, see above.
- `raster-chart-viewer/CLAUDE.md`, `RC-B3.md`, `RC-B4.md` are current (confirmed by reading them
  directly, not assumed from the reviews) — `review-4.md`'s required/optional fixes already
  brought them up to date before this pass.
- Non-obvious behaviour is explained in code structure (module docstrings in `chart-tools.js`/
  `ruler.js` name the chart-anchored model and the one-line rotation-validity invariant the plan
  itself asked for) and in `plan.md`'s own decision trail — no additional `notes/` entry is needed
  for anything specific to this one feature (see Knowledge harvest below for why).

## Security

`plans/rc3-chart-measuring/security-review.md` exists, dated, and reads APPROVED with zero
required fixes (see above).

## Unblock-condition check

No accepted debt in this feature names a specific command/script as its own unblock condition —
the deferred items (snap-to-ruler, harppi, compass rose, RC-B3's look-and-feel pass, RC-B4's
stroke-caching mitigation) are each a *next roadmap stage*, not a conditional departure with a
"fix it when X runs clean" clause, so there is nothing of that shape to execute here. The one
thing resembling a condition — RC-B4 point 1 ("could reasonably be fixed whenever `drawing.js` is
next touched") — was in fact fixed in this very branch (confirmed above, `RC-B4.md` already
records it) rather than left open.

## Acceptance boundary — what this DoD pass cannot reach

This is a fixture/static-check pass (ruff, mypy, pytest, `node --check`, `node --test`) plus a
reading of three Reviewer passes and one Security pass. It structurally cannot verify:

- **Whether 10 km read against the ruler actually reads as 10 km on the printed MGRS grid**, in
  several corners of the real Syria 32m chart, in a real browser. The 32 m/px constant is a
  measured research finding (`research/2026-12-08-chart-scale-mgrs.md`), not re-derived here, and
  no fixture renders real chart pixels — a scale error only a human eye against the printed grid
  would catch is invisible to every check above.
- **Whether the end-handle rotation and body-drag genuinely feel right with a real finger on a
  real tablet**, including the two-finger-pinch-vs-tool-drag interplay the plan's own Risks
  section calls out. Pointer-event wiring is correct per the code (confirmed by three review
  passes), but gesture *feel* is not a property any of these checks can observe.
- **Whether the ruler disappears and reappears correctly across a live 32m↔64m tier switch**, in
  the actual viewer UI — the tier-gating logic (`kindEnabled`) is confirmed at the code level, not
  watched happen on screen.

This is the same class of gap this role's own worked example (the F10 vocabulary / `Scan` driving
the wrong subsystem) names: a fixture can confirm the code does what it says: it cannot confirm
the code says the right thing to the right subsystem, or that a human reading an engraved scale
against a printed one agrees with the arithmetic.

## Acceptance testing — PASSED (live, already done before this gate)

The user already live-tested and approved the ruler, quoted verbatim in `snap-spec.md`:
*"ruler approved. perf, sec, merge. then drawing a line with the ruler."* (2026-12-09). Per that
same instruction's own ordering (perf review, then security review, then merge — both now done,
above), this DoD pass proceeds straight to merge without a fresh acceptance round: the user has
already given the explicit go-ahead for exactly this sequence.

Two acceptance items named in `plan.md`'s own "Stages" section were not separately confirmed live
by name in the acceptance docs read for this pass (reading 100 km of printed MGRS grid in several
corners; the 32m↔64m tier-gating reappear check) — carried forward as `#needs-flight` on the
`RC-3.md` roadmap entry rather than treated as blocking, consistent with this project's
live-acceptance-is-batched convention (root `CLAUDE.md`, "Workflow"; features merge on DoD, live
behaviour is flown when the user is next at the controls). **Branch to fly for these: `main`,
after this merge.**

## Knowledge harvest

`/notes-harvest` run over `plans/rc3-chart-measuring/{implementation,review,review-3,review-4}.md`.
Every candidate the mechanical extraction turned up was either (a) from the first, wholly
superseded screen-anchored build (the DOM-sibling-element approach, the `window.top` pointerup
fallback, the clamp/momentum machinery) — dead code as of this tip, so instructive only as
history already fully preserved in `plan.md`'s own superseded-decision trail, not a forward-
looking insight; or (b) a technical fact about the vendored OpenSeadragon 4.1.1 library (the
bubble-phase `contextmenu` handler's unconditional `preventDefault=false`) already captured as
agent memory (`.claude/agent-memory/implementer/reference_openseadragon_contextmenu_no_default_preventdefault.md`)
and independently re-confirmed by `review-3.md` against the vendored source — a durable technical
reference, but already in the store meant to carry it, with nothing in it that is
project-generalisable rather than OpenSeadragon-specific. **No new `notes/` entry added.** The one
genuinely generalisable lesson from this feature — a screen-anchored ("glass") UI metaphor for a
draggable tool over a pannable/zoomable canvas does not read naturally; anchor to content space
instead, exactly like RC-2's own strokes — is fully and specifically about this one feature's own
history, already carried in `plan.md`'s decision trail and this report's roadmap update, and does
not generalise past "when building a second chart-anchored tool, start from `chart-tools.js`'s
contract" — which the plan's own "Second-order effect" section already states for the next two
stages. Not worth a standalone `notes/` file on top of that.

**Recurring-fix pattern surfaced**: `accepted-items-ledger.sh`'s non-canonical-heading miss hit
this one plan **three times** within one feature's review cycle (Reviewer twice, DoD once) and is
now at six occurrences total across the project (see
`.claude/agent-memory/dod/feedback_accepted_items_ledger_misses_non_canonical_heading_phrase.md`,
updated by this pass). This is process debt, not code debt, and the memory file's own updated
text recommends treating it as settled rather than "worth raising at the next retro" — fixing the
script to match on structure, or having Architect enforce one canonical heading string
project-wide, is cheaper than a seventh hand-ledger.

## Milestone-completion question

**Does this stage's completion change what the next stage should be, or invalidate a downstream
assumption?** No invalidation; one clarification. `plan.md`'s own "Second-order effect" section
already answers this: the chart-anchored, multi-instance, persisted tool model and the real layer
list are exactly what the harppi and compass-rose stages will need, built once here rather than
redone twice more on top of the abandoned screen-anchored model. The one thing this stage's own
mid-course correction clarifies for planning the next two stages: **do not assume the first
UX read of a hand-held-instrument metaphor is right until it is live-tested** — this stage shipped
twice before the user's own two live checks settled chart-anchoring over screen-anchoring, and the
harppi/compass-rose specs (`harppi-spec.md`, `compass-rose-spec.md`) were themselves written before
that correction, so whoever plans either next should re-read them against the now-settled
chart-anchored model rather than assume their screen-space framing (if any) still holds.

## Verdict

**PASSED** at `fd37c99b`. All mechanical checks pass (full suite — no `slow` tests exist in this
subproject to distinguish a `--full` run from the ordinary one, so this run already is the full
suite); Reviewer's three passes and Security's one pass are all APPROVED with every required fix
confirmed landed; the performance review's one NOW item is confirmed fixed in the code, not just
claimed; every plan decision U1–U27/C1–C11 plus the two non-ID direct-feedback items is accounted
for as built, superseded, or correctly out of scope; git hygiene is clean; live acceptance of the
ruler itself is already done, by the user's own words. This verdict is scoped to `fd37c99b` only —
if the branch moves after this report, the verdict does not carry forward.
