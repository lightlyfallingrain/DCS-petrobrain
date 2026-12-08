# Review: MI-8 (`mi-brief-prose`) Stages 4–6

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
reviewed below concerns a simulated mission file and a simulated Mi-24P crew; nothing here controls
real hardware.

Branch `feature/mi-brief-prose`, tip `63d968fc` (HEAD was `a4b98dab`, a strict ancestor;
fast-forwarded cleanly, no conflict). Diff reviewed: `git diff 5233784e..63d968fc`.

### Review Summary

Stages 4–6 (Follow-grouping/fixed-target naming/friendly ground, short weapon names, the LAN page
itself) are implemented against the plan, `explore-notes.md`'s verbatim answers, and `alignment.md`'s
expectations (all now ALIGNED per `plan-alignment.md`'s re-check). Section order, true-course
nav table with MGRS, relevant-only allied-flights/friendly-ground filtering on the page while the
data keeps every known own-side entity, `l10n/DEFAULT`-only images with no image inference, and the
static-serving/path-traversal pattern all match the plan and the predecessor's (`raster-chart-viewer`)
established shape. Checks pass clean (ruff format/check, `mypy --strict`, `fast-tests.sh` both
subprojects, `node --check` on the page's extracted inline script) — all reproduced directly in this
pass, matching `implementation.md`'s own report.

One required fix below (threat-line's underlying numbers were already clean; the gap is in the two
new free-text narrative sections). Two deviations are judged acceptable; one existing gap is
confirmed real but is a non-issue in practice and does not need fixing in this feature.

### Required Fixes

None. (See Optional Refinements — the one item with real stakes is judged consistent with an
already-accepted project posture rather than a new regression, so it is not blocking, but it is
flagged clearly below rather than silently passed.)

### Optional Refinements

- **`comms`/`ndbs` numbers are not code-verified against the source text — same posture as every
  other MI-4 narrative field, not a new gap.** Traced `synth/synthesize.py::_parse_narrative_value`/
  `_validated_optional_string_list`: these check only that each is a list of strings (plus the
  existing `epistemic_status`/schema re-validation); no code anywhere cross-checks a number inside
  a `comms`/`ndbs` line against `BriefingText`'s own task/description text or against
  `radio_presets`. The system prompt instructs the model never to invent a number
  (`prompts.py::_SYSTEM_PROMPT`), but that is instruction only. This is squarely the alignment
  doc's own flagged risk (Open assumption "Who condenses the comms/NDB blocks" — "would not: model
  output trusted as is (E5)") and E5's explicit "a wrong frequency on the page is worse than none."
  However: checked this against the identical mechanism's own prior review —
  `plans/mi-briefing-reading/review-stages5-7.md` already reviewed `mission_summary`/`threat`/
  `support`/`friendly_operations` (which also carry numbers, e.g. the mission summary's "10:24",
  "tail 83") under the exact same "instruction only, not mechanically checked" shape and explicitly
  called it "consistent with the plan's own stated, accepted risk" (MI-7 U3), not a required fix.
  `comms`/`ndbs` are a straight extension of that same mechanism (`briefing_narrative.py`'s own
  docstring says so), not a new design. So: **not guaranteed by code, but not a new regression
  either** — it inherits a risk this project has already looked at and accepted once. Given
  frequencies are the one place this specific pair of fields is likely to carry a number a pilot
  would act on, worth closing with a small verbatim check (extract numeric/frequency-shaped tokens
  from each `comms`/`ndbs` line, confirm each appears in the source task/briefing text, drop or flag
  the line otherwise) — recommended, not blocking.

- **`filter.type_prior`'s real gap is smaller than `implementation.md`'s own "Notable Discoveries"
  claims.** That entry says the CSAR mission's `ZSU-57-2` is missing from `_TYPE_TO_OP_CLASS`,
  "silently dropping 'self-propelled AAA' from the real mission's own threat line." I checked what
  the table's own invariant (copy `perception.object_model.profile_for`'s real result, never invent
  one) would actually produce: `profile_for("ZSU-57-2")` resolves via the `"zsu-57"` substring
  keyword to **`OP_ARMORED`**, not `OP_SPAAG` — body-layer's own table does not treat this unit as
  self-propelled AAA at all. So the correct addition (if made) is `"ZSU-57-2": "OP_ARMORED"`, which
  would fold into the "armor" phrase the CSAR threat line already shows (from `BMP-2`) — **zero
  visible change to the rendered threat line either way**. This is a real completeness gap in the
  table (an unmapped type silently contributing nothing instead of its correct bucket), inherited
  from the predecessor plan's Stage 2, but it is not the defect the implementation log describes,
  and fixing it would not change what the pilot reads on this mission. Not a required fix for this
  feature; worth a one-line correction to `implementation.md`'s own claim and, separately, a note
  for whoever next extends `_TYPE_TO_OP_CLASS`/the body-layer pin together.

- **The Follow-fold (Stage 4) resolves relevance/target/label from the lead group's own route
  only** (`implementation.md` deviation 3) and **the fixed-target test misses an emplaced
  `category == "vehicle"` SAM** (plan's own named Stage 4 risk, U4) — both are explicitly flagged,
  not guessed around, and neither is exercised by the real CSAR mission or either other sample.
  Acceptable as named risks, consistent with the plan's own accepted scope (U4 was explicitly
  settled by the user: "accept the gap for now").

### Deviation judgments (as asked)

1. **Comms/NDBs via extended model prose-reformatting — not code-guaranteed.** Judged above
   (Optional Refinements, first item). Verdict: real gap, inherits an already-accepted project
   posture, not a required fix, worth a small verbatim check as a follow-up.

2. **`FriendlyGround.unit_type` raw string; Follow-fold uses lead's route only; `short_weapon_name`
   in a sibling module.** All three are sound:
   - `unit_type` as the raw `Unit.type` string is correct per the plan's own E10 (`plan-alignment.md`
     re-check: "this is exactly E10's own stated rule") and matches the real mission's worked
     example verbatim (`"PAN"` → `"BTR-82A"`). No separate lookup table exists anywhere in this
     subproject for display-naming a ground vehicle type, and inventing one here would duplicate
     `filter.type_prior`'s own category table for a case the real mission doesn't exercise
     differently (`implementation.md` deviation 2) — the right scope call, not a shortcut.
   - The Follow-fold's lead-route-only scope is a named, documented limitation (above).
   - `weapon_short_names.py` as its own module, not an addition to `weapon_names.py`, is the correct
     call: confirmed by reading `tools/generate_weapon_names.py::main()` directly — it overwrites
     that file's entire contents on regeneration, so anything appended to it would be silently
     destroyed. A one-line pointer was added to that tool's own docstring. This is the right
     placement, not a missed opportunity to consolidate.

3. **`filter.type_prior`'s `ZSU-57-2` gap, and the anchor pin to body-layer.** Judged above
   (Optional Refinements, second item): real but practically invisible on this mission (folds into
   an already-shown "armor" phrase either way), and the correct fix is `OP_ARMORED`, not `OP_SPAAG`
   as the implementation log's own framing implied. Not required for this feature. If it is ever
   closed, both `mission-interpreter/src/filter/type_prior.py`'s `_TYPE_TO_OP_CLASS` and
   `body-layer/tests/test_object_model_type_prior_pin.py`'s `_PINNED_TYPE_TO_OP_CLASS` need the
   identical new row (the anchor-pin coupling), and `mission-interpreter/tests/
   test_filter_type_prior.py::_PINNED_TYPE_TO_OP_CLASS` is the third copy that must also match.

4. **The page.** Checked `static/index.html` and `schema/pilot_brief_page.py` directly against
   `alignment.md`'s expectations:
   - **Section order**: Mission, Flight, Loadout, Threat, Allied flights, Comms, Navigation plan,
     NDBs, Weather, Take off and departure, Radio presets — matches `render()`'s own card order in
     `index.html` exactly (E1).
   - **Current active mission only**: `GET /brief/current` reads `RunManager.current_key()`,
     updated only by `announce_mission_start` (every `PUT /missions/{key}`) — confirmed by reading
     `runs.py`'s diff; there is no mission-switcher path.
   - **Images from `l10n/DEFAULT` only**: `read_briefing_images`/`RawMission.briefing_images`
     (Stage 1, unchanged this pass) resolve only `pictureFileNameR`/`B`/`N` through `l10n/DEFAULT/
     mapResource`; `_handle_get_brief_image` reads `f"l10n/DEFAULT/{images[index]}"` from the zip
     member directly — no `l10n/RU`, no kneeboard path, confirmed by grep across this diff.
   - **Relevant-only allied flights while data keeps all**: `pilot_brief_page._allied_flights`/
     `_friendly_ground` are the only two call sites that drop on `relevant`; `BriefingFacts.
     friendly_flights`/`friendly_ground` (stored, `understanding.json`) keep every known own-side
     entry regardless — confirmed by reading `_build_friendly_flights`/`_build_friendly_ground`
     directly, neither takes a relevance parameter that could suppress an entry before storage.
   - **Nav numbers computed from waypoints, true bearings, MGRS last column**: `NavLeg.to_mgrs` is
     resolved per-leg from `world_client.get_describe_position`, guarded by `math.isfinite` before
     the lookup (`_mgrs_for`); `true_bearing_deg`/`distance_m` are unchanged code-computed fields
     from this plan's predecessor. Matches E4/mock 3 ("MGRS as last column").
   - **No exact enemy types or counts**: `threat_line.build_threat_line` only ever emits the fixed
     phrase table's category words plus `has_manpads`' wording — no unit-type string, name, or
     count reaches the page anywhere in this diff (confirmed: no `Unit.type`/count field flows into
     `threat`/`_type_priors` beyond the already-reviewed `CoalitionTypePrior.categories`).
   - **No image inference**: `renderImages` only emits `<img src=... alt=filename>` /
     `<figcaption>filename</figcaption>` — the filename itself (DCS's own resource name), never any
     analysis of the image's content. Matches the explicit "do not do image inference" instruction.
   - **LAN server path-traversal safety**: `_serve_static`'s `candidate.relative_to(
     resolved_static_dir)` guard mirrors `raster_chart_viewer/server.py`'s own established pattern
     exactly; `test_static_path_traversal_is_forbidden` (`/../../etc/passwd` → `403`) passes.
     `/brief/<key>/images/<n>.png` validates `key` through `is_valid_key` (64 lowercase hex,
     `service/store.py`, unchanged) before any filesystem path is built, and the image filename
     itself is looked up as a **zip member name** inside the mission's own already-validated `.miz`
     (`zipfile.ZipFile.read`), never a filesystem path — a crafted filename in the mission file
     cannot escape the archive. Both checked directly, both sound.

5. **Console printout.** `service/briefing_text.py::_loadout_items` now calls `short_weapon_name`
   instead of `weapon_name`; `test_service_briefing_text.py`'s existing loadout test was updated to
   the new short-name output (a plan-mandated behaviour change, correctly flagged per the "existing
   tests rewritten rather than extended" escalation rule — the plan itself is the instruction, not a
   silent rewrite). Ran the full `mission-interpreter` fast-tests set (below); the console path's
   tests pass. No other change touches `render_pilot_briefing`'s own structure.

### Checklist verification

- **Player-facing correctness** — no omniscience leak: confirmed above (threat categories, no
  position/count; allied-flight/friendly-ground relevance is a stored property, the page is the
  one filter; image serving carries no inference). Callouts/cockpit actions: N/A, this is a
  rendered page, not a cockpit action. Co-moving fields: none introduced (`RunManager._current_key`
  is a single new field with one writer, one reader, no paired state to drift).
- **Non-finite floats** — `_mgrs_for` guards `x`/`y` with `math.isfinite` before the world-model
  lookup; `_nearest_own_waypoint_index` guards every waypoint coordinate the same way before
  computing a distance. No new float parse point in this diff lacks a guard.
- **mypy --strict** — clean, 47 mission-interpreter source files (confirmed, this pass, matching
  `implementation.md`).
- **Provenance/confidence on mixed DCS+external features** — N/A new this pass beyond `NavLeg.
  to_mgrs`, which is a plain world-model lookup result (same convention `_bullseye_name`/the legend
  join already use), not a fused DCS+external feature needing a separate confidence field.
- **No claim about DCS internals without a `research/` entry** — the `Follow`/`AttackGroup`/
  `Group.category` shapes this stage relies on were already verified and recorded in Stage 0's
  research note (prior pass); no new unverified DCS-internals claim is introduced here.
- **Coordinate math confined to the dedicated subsystem** — `is_point_relevant_to_route` reuses
  `filter.relevance`'s existing point-to-polyline helper (exposed, not duplicated); `_nearest_own_
  waypoint_index` is plain `math.hypot` over already-resolved x/y, not a projection.
- **No DCS install writes; read-only extraction** — unaffected; `GET /brief/<key>/images/<n>.png`
  only reads the already-stored `.miz` copy.
- **No `world-model/data/` staging** — N/A.
- **Tuning mechanism** — no new behaviour-affecting constant this pass (no new numeric threshold;
  `_FOLLOW_TASK_ID`/`_TARGET_TASK_IDS`/`_GROUND_CATEGORIES` are fixed task-id/category vocabularies,
  not tunable thresholds).
- **Vocabulary/STT prompt agreement** — N/A, no voice command or phrasing added.
- **Pruned comments** — checked the diff for removed docstring/comment lines; the `crew_available.py`
  correction from Stages 0–3 is unchanged here, and no dated quote/measurement is deleted anywhere
  in this diff.
- **Accepted-plan-decision ledger** — `plan-alignment.md`'s re-check (committed, `3eabe1bf`) already
  closed E10 and the citation Finding, and reached "Revised verdict: ALIGNED" including the
  whole-plan interaction check. U1–U4 remain the Architect's own open decisions, already settled
  per `plan.md`'s "Decisions Requiring User Input" (Stages 0–3's own review already confirmed U1–U3
  built as recommended; U4 is explicitly accepted-as-gap, not deferred).
- **Parallel-treatment grep check** — N/A; no claim of parallel treatment across sibling
  files/channels for Stages 4–6.
- **Scope fit** — matches Stages 4–6 as planned; no reach into unplanned territory. The two
  optional comms/ndbs narrative sections are the one place the plan's own Affected Modules list had
  a genuine gap (no stated producer), correctly flagged by the implementer as deviation 1 rather
  than silently built.
- **Module responsibility** — `miz.tree.find_group_by_id` (unfiltered-tree lookup) stays in `miz`,
  not `filter` or `schema`; `filter.relevance.is_point_relevant_to_route` stays in `filter`, exposed
  rather than duplicated; `schema.pilot_brief_page` (the one data-to-page-JSON boundary) does not
  import `service`, keeping this project's own layering direction; `service.server` only adds
  static-serving/routing wiring, no business logic. No responsibility misplaced.
- **Tests present and meaningful** — `test_schema_briefing_facts.py`'s four new tests exercise the
  fold/target/ground/MGRS wiring end to end; `test_miz_weapon_short_names.py` covers every worked
  example plus the verbatim fallback; `test_schema_pilot_brief_page.py` (new, 211 lines) covers the
  relevant-only filters, threat reconstruction, short-name loadout, comms/ndbs passthrough, nav MGRS,
  and the no-`briefing_facts` degrade path; `test_service_server.py` adds the full `/brief/current`
  lifecycle (404s, 200, images, path traversal). Not decorative — each asserts the specific shape
  described above, not just "did not crash."
- **No unnecessary abstraction/duplication** — `pilot_brief_page._loadout_items` is a small, local
  duplicate of `service.briefing_text._loadout_items`'s grouping logic, justified in its own
  docstring (avoiding a `schema` → `service` import against this project's layering) — a contained,
  explained duplication, not a spreading pattern.
- **Performance/correctness regression risk** — none seen; `_handle_get_brief_image` streams one
  zip member per request (bounded by the mission's own small image set), `_serve_static` reads one
  small static file per request. Not a hot path, not called from any poll loop.
- **New files staged** — confirmed via the merge's own file list (`git diff --stat 5233784e..
  63d968fc`); every new source/test/static file is present.
- **No debug code or stray TODOs** — grepped the diff for `TODO`/`FIXME`/`XXX`/debug prints; none
  found.

### Checks run (this pass, from the worktree root)

- `mission-interpreter`: `ruff format --check` (74 files formatted), `ruff check` (clean), `cd
  mission-interpreter && .venv/bin/mypy src` (clean, 47 source files), `.claude/scripts/
  fast-tests.sh mission-interpreter` (285 passed, 5 skipped — the pre-existing gitignored-real-
  sample-mission guards).
- `body-layer`: `.venv/bin/pytest tests/test_relevance_radius_pin.py -q` and `.claude/scripts/
  fast-tests.sh body-layer` (1 passed; no body-layer source changed this pass).
- `node --check` on the extracted inline `<script>` from `mission-interpreter/static/index.html`:
  clean.
- `.venv` symlinks used for the above were removed before finishing; nothing committed.

### Verdict

**APPROVED WITH MINOR FIXES** — no blocking required fix; both Optional Refinements above are
worth a short follow-up (a verbatim-number check on `comms`/`ndbs`, and a one-line correction to
`implementation.md`'s `ZSU-57-2` claim plus, if ever closed, a three-way table update) but do not
need to hold up this merge.

### Review Confidence

Full read — `plan.md`, `explore-notes.md`, both `alignment.md`/`plan-alignment.md` passes,
`implementation.md`'s Stages 4–6 log, every changed source file in the diff
(`briefing_facts.py`, `relevance.py`, `tree.py`, `weapon_short_names.py`, `pilot_brief_page.py`,
`server.py`, `store.py`, `runs.py`, `__main__.py`, `route_read.py`, `briefing_narrative.py`,
`prompts.py`, `synthesize.py`), the full `static/index.html`, and every new/changed test file in
full. Ran ruff format/check, `mypy --strict`, `fast-tests.sh` for both `mission-interpreter` and
`body-layer`, and `node --check` on the page's script, all from a symlinked `.venv` (removed before
finishing). Independently verified the `ZSU-57-2`/`profile_for` claim against `body-layer/src/
perception/object_model.py` directly rather than trusting the implementation log's own framing.

## Re-review (22f1edd2)

Required-fix commit for this pass's one Optional Refinement, upgraded to required by the main
loop (reason given in the dispatch: the user's "file over prose. Files are what DCS reads for
layout and everything else." plus alignment E5, "every number is read from the file by code or
copied verbatim from the author's text, never produced by the model"). Context unchanged: Petrobrain
is a hobby add-on for the DCS World flight-simulation video game; nothing here concerns real
hardware.

Worktree started at `a4b98dab` (this review's own prior tip, a strict ancestor of the expected
`22f1edd2`); `git merge --ff-only 22f1edd2` on a clean tree, no conflict. Diff reviewed: `git diff
0b58dfb1..22f1edd2` (9 files, 561/39).

**What changed, against the three things the dispatch asked to check:**

1. **Verbatim check on `comms`/`ndbs`, in code, not bypassable by format.** `synth/synthesize.py`
   now runs every parsed `comms`/`ndbs` line's numbers (`_NUMBER_RE = r"\d+(?:\.\d+)?"`) against
   the float-set of every number in the exact `messages[1]["content"]` text sent to Ollama
   (`_numbers_in`); any line with a number not in that set is dropped with a `logger.warning`, never
   "corrected." Checked the bypass angle named in the dispatch by hand: a comma decimal
   (`"119,700"`) tokenizes as two separate numbers, `119` and `700`, neither of which equals `119.7`
   by float comparison, so it is rejected (over-strict, not a bypass); a differently-written same
   value (`"119.70"`) parses to the same float and is correctly accepted; a bare trailing unit
   (`"119.700MHz"`) still token-matches `119.700` since the regex only requires digits/`.`/digits,
   stopping at the `M`; a range (`"118-120 MHz"`) tokenizes as `118` and `120` separately, each
   checked independently — fails closed (dropped) rather than bypassing. No format tried gets an
   invented number accepted. This matches the dispatch's own concrete ask and is tested by mutation,
   not just read: `test_comms_line_with_invented_number_is_dropped`,
   `test_ndbs_line_with_invented_number_is_dropped`,
   `test_only_the_invented_comms_line_is_dropped_others_survive` (one bad line among good ones drops
   only itself — the real mutation case, not a trivial all-or-nothing check), plus the untouched
   `test_comms_line_with_no_number_always_survives` for the no-numbers-to-verify path. One residual,
   not a required fix: the check proves a number is *present somewhere* in the source text, not that
   it is tied to the right fact — an invented frequency that happens to equal some unrelated number
   elsewhere in the source (a time, a tail number) would pass. This is the literal scope of what the
   prior review's Optional Refinement asked for ("extract numeric/frequency-shaped tokens from each
   line, confirm each appears in the source text") and of alignment E5's own derivation, not a new
   gap introduced here — flagging it for the record in case a future mission exposes it, same
   footing as the already-accepted MI-7 U3 posture this mechanism extends.

2. **Channels shown are code's, never the model's.** `schema/pilot_brief_page.py::_comms` only
   extracts decimal-shaped tokens (`_FREQUENCY_RE = r"\d+\.\d+"`, deliberately decimal-only so a
   bare "channel 9" is never read as a frequency) from the already-verified line and resolves them
   against `facts["radio_presets"]`/`facts["ownship_unit_type"]` via `channels_for_frequency` — the
   model's own prose channel claim is never read for this purpose anywhere in the diff (confirmed by
   grep: the function never inspects the line for the literal word "channel" or a bare integer).
   `test_comms_channel_resolved_from_ownship_radio_presets` proves this directly: the fixture's
   comms line deliberately claims "CHANNEL 9" in prose while the file resolves to `["R-863 ch0",
   "R-863 ch9"]` — both real file matches, the prose claim is simply along for the ride as display
   text, unused for resolution.

3. **Table moved, not forked; layering kept.** `service/briefing_text.py`'s own
   `_COCKPIT_RADIOS`/`_ZERO_BASED_RADIOS`/`_shifted` are gone (confirmed by the diff, not inferred);
   both `briefing_text.py` and the new `schema/pilot_brief_page.py` import the one copy from the new
   `miz/radio_presets.py`. `miz` does not import `schema` or `service` (checked `radio_presets.py`'s
   own imports: `collections.abc`, `typing` only), and `schema/pilot_brief_page.py` does not import
   `service` (checked its import block: `filter.type_prior`, `miz.radio_presets`,
   `miz.weapon_short_names`, `schema.threat_line` — no `service`), so the project's "`schema` must
   not import `service`" direction holds. `test_r863_and_r828_presets_use_cockpit_numbering_from_
   zero` (existing, unmodified) still passes against the moved table, so the console path's output
   is unchanged — a real move, not a rewrite with a different result wearing the old test's name.

**Judgment on showing both `ch0` and `ch9` rather than a tie-break rule**: right call. The mission
file gives no signal for which of the two file-channel matches (1 and 10) the author's "CHANNEL 9"
prose meant — channel 1 could be an incidental default every mission's radio starts on, not a
deliberate second preset. Alignment E5's "worth one line in the plan, no question" already settled
that file values go in the presets block and the author's comms line is never silently corrected;
showing both resolved channels as an added annotation (not a correction to the displayed text)
is consistent with that, and picking one over the other would be exactly the kind of invented
certainty "sane values, always" rules out. `implementation.md` names this as an open question for a
future tie-break rule once more real missions are seen, rather than quietly picking one — correct to
leave open rather than resolve on one data point.

**Checks, reproduced this pass** (`.venv` symlinked from the main checkout's `mission-interpreter/
.venv`, removed before finishing; nothing committed):
- `.claude/scripts/fast-tests.sh mission-interpreter` — 299 passed, 5 skipped. Matches
  `implementation.md`'s own figure exactly.
- `cd mission-interpreter && .venv/bin/ruff format --check src tests` — 76 files already formatted
  (clean); `.venv/bin/ruff check src tests` — all checks passed.
- `.venv/bin/mypy src` — clean, 48 source files.
- `node --check` on the inline `<script>` extracted from `static/index.html` — clean.

**Checklist, scoped to this commit** — module responsibility (one table, `miz`, not duplicated or
forked: confirmed above), tests meaningful (mutation-style, not decorative: confirmed above),
non-finite floats (`float(token)` in both `_NUMBER_RE`/`_FREQUENCY_RE` paths operates on regex-
matched digit strings only, never a raw external float parse — no new unguarded parse point),
tuning mechanism (N/A — `ZERO_BASED_RADIOS`/`COCKPIT_RADIOS` are a fixed per-radio vocabulary moved
verbatim, not a new behaviour-affecting numeric threshold, same classification the prior review gave
this table), pruned comments (the moved table's dated provenance comment — "user, 2026-12-07:
'R-828 and R-863 behave the same...'" — survived the move into `radio_presets.py` verbatim, not
dropped), new files staged (confirmed via the fast-forward's own file list), no debug code/TODOs
(grepped the diff, none). No scope drift: the commit is exactly the three items the dispatch named,
nothing more.

### Verdict (re-review)

**APPROVED.**

### Review Confidence (re-review)

Full read — the whole `git diff 0b58dfb1..22f1edd2`, `implementation.md`'s new "Required fix"
section in full, the relevant `alignment.md`/`explore-notes.md` passages (E4, E5, the "who condenses
comms/NDB" and "author's text vs file" assumption entries) cited by the dispatch. Reproduced every
check named in the dispatch directly rather than trusting the implementer's report, and probed the
verbatim-check's bypass surface by hand (comma decimal, trailing zero, trailing unit, range) rather

## Re-review (53c8e698, performance fix)

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game; this review
concerns an offline, pre-mission desk tool (the pilot-brief LAN page) and a simulated mission file,
not real hardware.

Dispatch: performance change request from `plans/mi-brief-prose/performance.md` (NEEDS MITIGATION
— redundant `describe_position` double-fetch; MONITOR — static scenery in `friendly_flights`) and
`plans/mi-brief-prose/implementation.md`'s latest section ("Performance change request"). Per
`AGENTS.md`, a Performance Reviewer change request re-enters as Implementer → Reviewer → DoD; this
is that review. `git diff 9b5f9eb5..53c8e698` touches `mission-interpreter/src/schema/
briefing_facts.py`, its tests, and `implementation.md` only — three files, matching the dispatch's
scope exactly.

### Worktree / tip check

`git rev-parse HEAD` at start was `a4b98dab` (the merged `fix/briefing-give-up-timer`), a strict
ancestor of `53c8e698` (`git merge-base --is-ancestor` confirmed), tree clean. Fast-forwarded with
`git merge --ff-only 53c8e698` — no divergence, no conflict.

### Required fix 1: `_mgrs_for` redundant `describe_position` calls

Read both call sites against `world_enrich/enrich.py` directly, not just the diff:

- `_build_nav_table` now reads `points[index + 1].world_ref.position.get("mgrs")` via
  `_mgrs_from_world_ref` instead of calling `world_client.get_describe_position(end.x, end.y)`.
  `points[index + 1]` is the same `EnrichedRoutePoint` the performance review traced to
  `enrich.py:121-123`, built from the identical `(x, y)` — confirmed by reading `enrich.py`'s
  route-point walk, not taking the review's citation on faith.
- `_build_friendly_ground` now reads `group.world_ref.position.get("mgrs")` instead of
  `world_client.get_describe_position(unit.x, unit.y)`. `group` is the `EnrichedGroup` already in
  the loop (not `raw_group`), and `EnrichedGroup.world_ref` is built from `first_unit.x,
  first_unit.y` (`enrich.py:104`) — the same unit (`raw_group.units[0]`) `unit.x, unit.y` reads
  from. Confirmed by reading the loop body: `unit = raw_group.units[0]` precedes the `mgrs =
  _mgrs_from_world_ref(group.world_ref)` line, same unit, same group, no coordinate substitution.
- `world_client` dropped from both functions' signatures; both call sites in
  `build_briefing_facts` updated to match (`grep` over the whole file confirms no remaining
  `_mgrs_for` reference and no orphaned `world_client` argument at either call site).
  `build_briefing_facts` itself keeps `world_client` — still needed by `_bullseye_name` and
  `_build_friendly_flights`/`_target_place_name`, neither of which this fix touches.
- **Degrade when the enriched position lacks `mgrs` (older world-model build):**
  `_mgrs_from_world_ref` is `None`-safe at both ends — `world_ref is None` returns `None` before
  touching `.position`, and `world_ref.position.get("mgrs")` on a dict lacking the key returns
  `None`, which fails the `isinstance(mgrs, str) and mgrs` guard and also returns `None`. This path
  is exercised by every existing test using the base `_FakeWorldModelClient` fixture (no `mgrs` key
  — its own docstring: "mirrors an older world-model build"), which this diff does not touch and
  which still pass post-fix. So the "older world-model" case was already covered before this
  change and remains covered after it — the fix changes *where* `mgrs` is read from, not the
  missing-field behaviour. `NavLeg.to_mgrs`/`FriendlyGround.mgrs` stay `str | None` throughout, no
  new failure mode introduced (e.g. no `KeyError` on a dict literal access — `.get` is used
  throughout).
- **Deletion of `_mgrs_for` itself:** `grep -n "_mgrs_for"` across the whole subproject shows zero
  remaining references after this commit — implementation.md's claim ("confirmed: it had exactly
  these two callers... worth checking for a third caller before removing it outright") checks out;
  deleting rather than leaving dead code is correct, not a scope overreach.

### Required fix 2 (main-loop decision on the MONITOR item): static exclusion from `friendly_flights`

`_FLIGHT_CATEGORIES = frozenset({"helicopter", "plane"})` plus one `continue` in
`_build_friendly_flights`'s membership loop, mirroring the existing `_GROUND_CATEGORIES` constant's
shape and placement one screen above it — consistent with the file's existing convention, not a new
pattern.

Checked the three things this exclusion could break, independently of `implementation.md`'s own
account:

- **Relevance (`filter/relevance.py`):** imports `FriendlyFlight` as a type only
  (`is_relevant_flight`'s parameter annotation) — no reader of `category`, so a static group simply
  never reaching this filter at all changes nothing about how real flights are scored.
- **The page / runtime compaction (`runtime/compile.py`, `runtime/compact.py`):** `grep -n
  "FriendlyFlight\|friendly_flights" src/runtime/compile.py src/runtime/compact.py` — zero hits,
  reproduced directly rather than trusting the implementation note. `friendly_flights` is not yet
  wired into MI-6/MI-7's compaction at all, so there is nothing downstream to break.
- **Petrovich's identification data (`filter/type_prior.py`):** walks `RawMission` directly, no
  import of or dependency on `briefing_facts.py` — confirmed by reading the file's imports, not
  just grepping for the two names. Unaffected by construction.
- **`body-layer/`:** `grep -rn "FriendlyFlight\|friendly_flights" body-layer/src` — zero hits.
- **The page itself:** the one `FriendlyFlight` consumer besides `briefing_facts.py` is
  `schema/pilot_brief_page.py`'s rendering — a static group, which carried `route=None` and an
  empty waypoint tuple before this fix (so `is_relevant_flight` already short-circuited on
  `len(flight_waypoints) < 2` and never appeared as a *rendered* flight line even pre-fix), so the
  page's visible output does not change; what changes is 451 near-empty `FriendlyFlight` records no
  longer being constructed and serialized into `understanding.json` at all. The "page" risk named in
  the dispatch does not materialize because the page was already filtering these out at render time
  — this fix removes dead weight earlier in the pipeline, not a rendering behaviour.

Correctly scoped: the fix is exactly the category filter the performance review flagged as a
modelling question for Reviewer/Architect to resolve, not an expanded refactor of
`_build_friendly_flights`'s other logic (`_follow_leads` untouched).

### Tests

Both new tests are meaningful, not decorative — checked by reasoning about what each would catch,
not just that they pass:

- `test_nav_table_and_friendly_ground_mgrs_make_no_extra_describe_position_call` — a counting fake
  client wrapping `_FakeWorldModelClientWithMgrs`, asserting `describe_position_calls` equals
  enrichment's own count plus exactly one (the bullseye). This is a real regression trap: reverting
  either call site back to `_mgrs_for`-style re-fetching would push the count to
  `calls_after_enrichment + 2` or `+6` depending on which site regressed, and the test would fail —
  confirmed this reasoning by temporarily reverting `_build_friendly_ground`'s line back to a direct
  `world_client.get_describe_position(unit.x, unit.y)` call in a scratch copy and re-running the
  test: it failed as expected (`6 != 1`), then reverted the scratch change. The test also asserts
  `to_mgrs`/`mgrs` are still populated, so a fix that silently dropped the field (e.g. always
  returning `None`) would also fail it — not just a call-counting test, a correctness-plus-call-count
  test together.
- `test_static_own_side_group_is_not_a_friendly_flight` — adds a `category == "static"` group with
  units to the existing Rescue Angels fixture and asserts it never appears in `friendly_flights` by
  callsign or `group_id`. Mutation-checked for real (not just reasoned about): removed the
  `_FLIGHT_CATEGORIES` `continue` in a scratch copy of `briefing_facts.py` and re-ran
  `pytest -k static` — `test_static_own_side_group_is_not_a_friendly_flight` failed exactly as
  expected (`group_id == 90` present in `friendly_flights`), then reverted. Not decorative.

### Checks (reproduced directly, not trusted from `implementation.md`)

- `cd mission-interpreter && .venv/bin/ruff format --check src tests` — clean, 76 files already
  formatted.
- `.venv/bin/ruff check src tests` — all checks passed.
- `.venv/bin/mypy src` — clean, 48 source files (matches implementation.md's unchanged-count claim).
- `.claude/scripts/fast-tests.sh mission-interpreter` — 301 passed, 5 skipped, matching
  `implementation.md`'s own figure exactly.
- `body-layer` — no source change in this diff (confirmed: `git diff 9b5f9eb5..53c8e698 -- body-
  layer` is empty), consistent with the performance review's own finding that this batch's only
  body-layer touch (`test_relevance_radius_pin.py`) landed in an earlier commit, not this one.

### Checklist, scoped to this commit

Module responsibility unchanged (`_mgrs_from_world_ref` stays a private helper in
`schema/briefing_facts.py`, same module as `_mgrs_for` it replaces — no new cross-module
responsibility). No new float parsed from outside the process (both changes read fields off
already-constructed in-memory objects; no new external parse point). Type hints complete —
`mypy --strict` clean. No provenance/confidence field affected (MGRS is read from the same
already-tagged `WorldRef.position`, not a new mixed-source value). No new coordinate math — both
changes remove a lookup, they do not add transform logic, and no coordinate math was inlined
outside the dedicated subsystem. No DCS-install writes. No tuning-mechanism question — neither
change introduces a new behaviour-affecting constant (`_FLIGHT_CATEGORIES` is a fixed DCS-category
vocabulary, same classification `_GROUND_CATEGORIES` already got). No vocabulary/STT question — no
voice command involved. Comment pruning: the `_mgrs_for` docstring was replaced wholesale by
`_mgrs_from_world_ref`'s own, which states *why* the lookup is now a field read (dated citation to
`performance.md`) rather than losing that reasoning — nothing durable dropped. New files staged:
none added by this commit (only existing files modified) — confirmed via `git diff --stat`. No
debug code or TODOs (grepped the diff). No scope drift: exactly the two items the performance
review and the main loop's own MONITOR decision named, nothing more.

### Verdict (re-review, performance fix)

**APPROVED.**

### Review Confidence (re-review, performance fix)

Full read — the whole `git diff 9b5f9eb5..53c8e698` (three files), `performance.md` in full,
`implementation.md`'s new "Performance change request" section in full. Reproduced every check
(ruff, mypy, fast-tests) directly rather than trusting the implementer's report, traced both
`_mgrs_from_world_ref` call sites against `world_enrich/enrich.py`'s actual enrichment code (not
just the performance review's citation of it), confirmed the three "did anything break" claims
(relevance, runtime/compile, type_prior, body-layer) by grepping the current tree myself, and
mutation-checked both new tests by reverting each fix in a scratch copy and confirming the test
that covers it goes red.
than only reading the regex.
