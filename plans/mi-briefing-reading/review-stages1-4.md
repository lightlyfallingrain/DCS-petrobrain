### Review Summary

Reviewed MI-7 Stages 1-4 (`plans/mi-briefing-reading/plan.md`) as implemented in
`mission-interpreter/` across commits `753f1cdc` (Stage 1), `9b1543cf` (Stage 2), `7e929265`
(Stage 3), `a9a44ba7` (Stage 4), plus `implementation.md` (`9b4510fe`) against the plan's amended
U1-U5 decisions, `explore-notes.md`, root `CLAUDE.md`, and `mission-interpreter/CLAUDE.md`.
Stages 5-7 are not built and are out of scope for this review.

Branch verification: this worktree's HEAD (`6c7b8d6f`) was a strict ancestor of the expected tip
`9b4510fe3afbad21fdb01548edc519dc96b4eea3` (the tip is checked out in a sibling worktree,
`../DCS-petrobrain-mi-briefing`, on its own branch, which does not block an ff-only merge of a
different branch in this worktree) and the tree was clean, so `git merge --ff-only
9b4510fe3afbad21fdb01548edc519dc96b4eea3` was run and succeeded; HEAD now equals the expected sha.

Checks run from inside this worktree's `mission-interpreter/` (symlinked `.venv` to the main
checkout's, not committed):
- `ruff format --check src tests`: pass (61 files already formatted)
- `ruff check src tests`: pass
- `mypy --strict` (`cd mission-interpreter && .venv/bin/mypy src`): pass, 40 source files
- `.claude/scripts/fast-tests.sh mission-interpreter`: 146 passed, 3 skipped (matches
  `implementation.md`'s own reported numbers)

**Strengths**: Stage 1's deletion is clean (no orphaned references beyond historical docstring
mentions of the retired mechanism). Stage 2's side-aware filter exactly matches the plan's U-answer
and is covered by thorough tests (own-side hidden/planner/MFD-hidden kept, own-side late-activation
dropped, any other side's visible group dropped, `own_side=None` denies everything, a
belt-and-suspenders serialized-string leak check). Stage 3's `type_prior` module is a correctly
scoped, position-free identification-only exception, documented at the one place the invariant is
stated (plan's own Invariants section and the module's own docstring), with a genuine
`ThreatSignal`-shaped-leak regression test re-homed from the deleted module. Stage 4's
`briefing_facts.py` conversions (QNH, from-bearing wind, turbulence, true-course nav) match the
plan's worked numbers and the "no guessed value" posture is correctly implemented for every
*missing*-field case (weather, bullseye, departure field, friendly flights all degrade to
`None`/empty rather than a default). The four documented deviations in `implementation.md` are all
well-reasoned and each is caught by a concrete mechanism (a failing JSON-serialization test for the
`frozenset`->`tuple` change; a real circular-import constraint for the briefing_facts signature;
the real Rescue Angels mission's own group structure for the friendly-flights count correction; a
reasonable no-op substitution for the nav-table fixture mission). Author-only-knowledge boundary
holds throughout: no hidden-unit position, count, or name reaches any output except through the
declared `type_prior` exception, which never carries a position/count/name itself.

### Required Fixes

1. **`type_prior.py`'s "pinning test" does not pin against body-layer; it pins against a copy of
   itself.** `tests/test_filter_type_prior.py::test_pinning_copied_rows_match_body_layer_object_model`
   imports `filter.type_prior._TYPE_TO_OP_CLASS` and asserts it equals a hand-typed `expected` dict
   that is a verbatim duplicate of the same literal rows already in `type_prior.py`. It never calls,
   imports, or otherwise reads `body-layer/src/perception/object_model.py`'s actual `profile_for`/
   `DEFAULT_OP_CLASS` at test time. I confirmed the two tables currently agree by running
   `profile_for` from `body-layer/.venv` against every unit-type string in the copied table — they
   match today — but that is a one-time manual check, not what the test enforces. If
   `object_model.py`'s keyword table changes tomorrow (a new `"t-55"` row re-bucketed, a renamed
   `op_class` constant, a MANPAD-handling change), this test keeps passing, because it never reads
   that file. This directly contradicts: (a) the plan's own Stage 3 test requirement ("a future
   change to either side's table that isn't mirrored in the other fails this test, not silently");
   (b) `implementation.md`'s claim ("a pinning test against the literal `op_class` values checked
   directly against body-layer's `perception.object_model.profile_for`"); and (c) the precedent it
   claims to follow, `test_miz_mission_key.py` — that test's own pin is against one *externally
   computed* value (a SHA-256 over fixture bytes) that both sides independently assert against, so a
   drift in *either* side's implementation changes what it computes and fails that side's own test.
   `type_prior`'s version has no such independent anchor; both "sides" of the comparison live in the
   same file, maintained by the same hand. Fix: either give the test a real second source of truth
   (a test-only, clearly-commented import of `body-layer.src.perception.object_model.profile_for`/
   `DEFAULT_OP_CLASS` purely for this assertion — a departure from module independence that, like the
   `mission_key` case, would need the same "both sides assert against one value" framing stated
   explicitly as the reason — or some other mechanically enforced cross-check), or correct the test's
   and `implementation.md`'s claims to say plainly that this is a one-time manual check with no
   regression protection, so a future reader does not rely on a guarantee that isn't there.

2. **New Stage 4 float fields parsed from the `.miz` file with no `math.isfinite()` check, the
   recurring category this project's own Reviewer/DoD memory already tracks (ninth prior instance:
   `.claude/agent-memory/reviewer/feedback_route_read_missing_isfinite_check.md`; this is at least
   the tenth).** `miz/reader.py`'s `_parse_coalition` (`float(bullseye_node["x"])`,
   `float(bullseye_node["y"])`, new `Coalition.bullseye`) and `_parse_group`
   (`float(frequency_raw)`, new `Group.frequency`) both parse directly from untrusted `.miz` content
   with a bare `float()` and no finiteness check anywhere between the parse and where the value is
   used. These are **new** fields added by this stage, not a pre-existing gap being carried forward.
   Consequences, confirmed by reading the call chain (no test exercises either):
   - `schema/briefing_facts.py::_bullseye_name` passes `coalition.bullseye`'s `x`/`y` straight into
     `world_client.get_describe_position(x, y)` — an HTTP call (`urllib.parse.urlencode`) that would
     send a NaN/Inf coordinate to world-model's `/describe_position` endpoint with no local rejection.
   - `Group.frequency` reaches `BriefingFacts.friendly_flights[].frequency_mhz` unchecked, which is
     carried through `MissionUnderstanding`/`RuntimeMissionUnderstanding` into body-layer's
     `belief.briefing.MissionReading` blob (the plan's own "How far Petrovich's data travels"
     section) and will eventually be printed in the brief (Stage 7, not yet built, but the field
     exists and travels now).
   - `_build_weather`'s own conversions (`qnh_mmhg`, `temperature_c`, wind `speed`/`dir` per level,
     `turbulence_mps`) are all `float()` over values read from `raw.weather` (also `.miz`-file
     content) with the same gap — a lower-priority instance of the same pattern, since `weather` as
     a raw field pre-dates this plan, but Stage 4 is the first code to parse and expose these as
     typed numeric fields that reach the brief/storage.

   This is not a hypothetical: it is exactly the category root `CLAUDE.md`'s "Sane values, always"
   section calls a defect "wherever it comes from," and this plan's own Invariants section claims
   ("no value is ever a plausible-looking default") without actually guarding the NaN/Inf case (that
   section only guards the *missing*-field case, which is correctly handled). Fix: add
   `math.isfinite()` checks at the parse (mirroring `runtime/route_read.py`'s own precedent, the
   fix for the ninth instance) for `bullseye`/`frequency` in `miz/reader.py`, and for the weather
   fields either at parse or in `_build_weather`, degrading to `None`/omitted on failure (same
   posture as the existing "no guessed value" rule) rather than propagating; add a test proving a
   NaN/Inf source value is rejected rather than reaching `BriefingFacts` or a world-model call.

### Optional Refinements

- `player_intent/main.py::interpret`'s docstring still says "synthesize purpose/task/known_threats"
  (added by the Stage 4 commit's own docstring edit) — `known_threats` was removed entirely in
  Stage 1. Cosmetic; fix opportunistically. (optional)
- The plan's "Effort against value" section describes "changes the schema twice (`SCHEMA_VERSION`
  bump)"; the implementation bumps `SCHEMA_VERSION` once (to 2, in Stage 1) and adds Stages 3/4's
  new fields under that same version without a second bump. The in-code comment's reasoning (new
  fields don't need a fresh bump given `service/store.py`'s existing "any version mismatch is
  simply not current" handling) is sound and not a defect, but the plan's own wording and the
  actual cadence disagree; worth a one-line reconciling note in `implementation.md` if there's a
  next pass over this plan. (optional)

### Verdict

NEEDS REVISION

### Review Confidence

Full read: both plan decision sections (U1-U5), `implementation.md`'s deviations and discoveries,
every stage's full diff (`git show` on all four commits), `briefing_facts.py` and `type_prior.py`
in full, both new test files in full, `test_filter.py`'s Stage 2 tests, and the wiring in
`player_intent/main.py`/`schema/build.py`/`runtime/route_read.py`. Confirmed the type_prior pinning
claim by independently running body-layer's real `profile_for` against every copied unit-type
string from the main checkout's `body-layer/.venv` (worktree has no own venv for body-layer).
`explore-notes.md` was read for the decisions sections' context but not exhaustively line-by-line
beyond what the plan's own quoted excerpts already carry forward. Stages 5-7 were confirmed absent
(no `schema/territory.py`, no `briefing_text.py` rewrite, no legend-question code) but not reviewed
otherwise, per the task's scope.

---

## Fix round, 2026-12-07

Reviewed commit `a021716b` ("MI-7 review fixes: real type_prior cross-subproject pin, non-finite
float guards") plus implementer-memory commit `b257a73a`, against this review's two required
fixes, as described in `implementation.md`'s "Review fixes" section.

Branch verification: this worktree's HEAD (`6c7b8d6f`) was a strict ancestor of the expected tip
`b257a73a71cc1446fe888dc560aa301d08d168f3` and the tree was clean, so `git merge --ff-only
b257a73a` was run and succeeded; HEAD now equals the expected sha.

### Required fix 1 — type_prior.py's self-pinned test

**Resolved.** The old `test_pinning_copied_rows_match_body_layer_object_model` (asserted
`type_prior._TYPE_TO_OP_CLASS` against a hand-typed `expected` dict in the same test file) is
replaced by `test_miz_mission_key.py`'s own precedent: one externally-fixed anchor tuple
(`_PINNED_TYPE_TO_OP_CLASS`), computed once by actually running `profile_for`, copied verbatim
into both `mission-interpreter/tests/test_filter_type_prior.py` and the new
`body-layer/tests/test_object_model_type_prior_pin.py`. Confirmed the two copies of the anchor
table are byte-identical (diffed the two literal tuples directly).

**Verified by mutation, both directions, run then reverted:**
- Changed `"T-55"`'s `op_class` in `body-layer/src/perception/object_model.py` from
  `"OP_ARMORED"` to a nonsense value → `body-layer/tests/test_object_model_type_prior_pin.py::
  test_profile_for_op_class_matches_the_shared_anchor_table` failed, as expected.
- Changed `"T-55"`'s entry in `mission-interpreter/src/filter/type_prior.py`'s
  `_TYPE_TO_OP_CLASS` to a nonsense value → `mission-interpreter/tests/test_filter_type_prior.py::
  test_pinning_rows_match_the_shared_anchor_table` failed, as expected (one other, unrelated test
  in the same file also failed on this specific row — `test_late_activation_group_still_
  contributes_its_type` — which is itself a sign the row is load-bearing elsewhere too, not a
  problem with the fix).

Both subprojects' own test now fails on a real drift in either table, with neither importing the
other. This matches `implementer.md`'s own `[[feedback_cross_subproject_pin_needs_external_
anchor]]` memory note and this role's `feedback_a_literal_pin_is_not_a_drift_guard`/
`feedback_equivalence_test_must_not_import_the_code_it_pins` memories — no new reviewer memory
needed; the existing ones already name this exact shape.

### Required fix 2 — missing math.isfinite() guards

**Resolved.** `miz/reader.py` gained `_finite_float` (mirrors `runtime/route_read.py`'s own
precedent); both `_parse_coalition`'s `bullseye` and `_parse_group`'s `frequency` now route
through it, degrading to `None` on NaN/Inf — the same outcome a *missing* field already gets.
`schema/briefing_facts.py::_build_weather` gained the equivalent `_finite_or_none`: a non-finite
`qnh`/`temperature`/`cloud_base`/`turbulence` degrades the whole `Weather` to `None`; a non-finite
`speed`/`dir` on one wind level drops only that level. `_bullseye_name` already null-checks
`coalition.bullseye` before use, so a rejected bullseye correctly never reaches the world-model
call that was this fix's main concrete risk.

**Verified by mutation**: stripped the `math.isfinite` guard out of `_finite_float` (made it a
bare passthrough) and reran `test_reader.py -k finite` — 5 of the 9 new/touched tests failed red,
including `test_parse_coalition_rejects_non_finite_bullseye` and
`test_parse_group_rejects_non_finite_frequency`, confirming the tests exercise the real guard and
not a vacuous assertion. Reverted.

New tests are specific and exercise the guard directly (11 new: 6 in `test_reader.py` —
`_finite_float` parametrized over nan/inf/-inf plus pass-through/missing-value/coalition/group
cases — and 5 in `test_schema_briefing_facts.py` covering all four `Weather` scalars plus the
per-level wind skip), not decorative.

### What the fix itself might have broken — checked

- No other call site reads `Coalition.bullseye`/`Group.frequency`/`_build_weather`'s output
  besides the single production paths already covered by the review (`_bullseye_name`,
  `BriefingFacts.friendly_flights`, `build_briefing_facts`'s weather assembly) — grepped, one
  call site each.
- `turbulence_mps` is multiplied by `_TURBULENCE_MPS_PER_UNIT` *after* the finiteness check, not
  before — a finite value times a finite constant stays finite, so this ordering is fine.
- No new float field was added anywhere else in this commit, so the two fixed call sites are the
  complete set the required fix named.

### Checks (both subprojects, from inside each with its own venv, symlinked and removed after)

mission-interpreter:
- `ruff format --check src tests`: pass (61 files already formatted)
- `ruff check src tests`: pass
- `cd mission-interpreter && .venv/bin/mypy src`: pass, 40 source files
- `.claude/scripts/fast-tests.sh mission-interpreter`: 160 passed, 3 skipped

body-layer:
- `ruff format --check src tests`: pass (249 files already formatted)
- `ruff check src tests`: pass
- `cd body-layer && .venv/bin/mypy src`: pass, 102 source files
- `.claude/scripts/fast-tests.sh body-layer`: 2 passed (the one new/touched file,
  `test_object_model_type_prior_pin.py`; confirmed its full content runs and passes directly)

### Optional refinements (from the first pass)

Both addressed per `implementation.md`: `player_intent/main.py`'s docstring no longer says
`known_threats` as a current field (the one remaining mention correctly describes it as removed
by Stage 1); `implementation.md` gained a reconciling note on the actual `SCHEMA_VERSION` bump
cadence.

### Verdict

APPROVED

### Review Confidence

Full read of the fix commit's diff (all 8 changed files) and both new/changed test files in
full. Both required fixes verified by mutation (edit the guarded code, confirm red, revert) rather
than by reasoning alone, per this task's instruction. Did not re-review Stages 1-4's own logic
beyond what the fix touched — that was this file's first-pass scope and is unchanged by this
commit. Stages 5-7 remain unbuilt and out of scope.
