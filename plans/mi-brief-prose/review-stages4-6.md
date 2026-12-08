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
