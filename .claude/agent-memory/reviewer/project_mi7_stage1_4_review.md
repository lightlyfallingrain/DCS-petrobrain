---
name: mi7-stage1-4-review
description: MI-7 (mi-briefing-reading) Stages 1-4 reviewed NEEDS REVISION -- a third/fourth instance of the already-known "literal pin is not a drift guard" pattern, plus a new (tenth-ish) isfinite-at-parse miss, both on new code in an otherwise clean, well-scoped author-only-knowledge rework.
metadata:
  type: project
---

Reviewed 2026-12-07 against `plans/mi-briefing-reading/plan.md` (U1-U5 amended), `implementation.md`
(`9b4510fe`), four stage commits. Verdict NEEDS REVISION, two required fixes, full account in
`plans/mi-briefing-reading/review-stages1-4.md`.

**What was solid**: Stage 1's deletion (threat_signals mechanism) left no orphaned functional
references. Stage 2's side-aware `crew_available` filter is an exact, well-tested match for the
user's own-side/late-activation rule. Stage 3's `type_prior` module is a correctly scoped,
documented, position-free author-only-knowledge *exception* (stated once, at the Invariants
section, matching root `CLAUDE.md`'s instruction not to let a future reviewer "fix" it away or
widen it). Stage 4's weather/nav/loadout conversions match the worked numbers and the "no guessed
value" rule is correctly implemented for every *missing*-field case.

**Required fix 1**: `tests/test_filter_type_prior.py`'s `test_pinning_copied_rows_match_body_layer_
object_model` is the same failure mode [[feedback_a_literal_pin_is_not_a_drift_guard]] and
[[feedback_equivalence_test_must_not_import_the_code_it_pins]] already name: it asserts
`type_prior.py`'s own copied dict equals a hand-duplicated copy of itself in the test file, never
reading `body-layer/src/perception/object_model.py` at all. The plan explicitly required a real pin
("a future change to either side's table that isn't mirrored in the other fails this test"), citing
`test_miz_mission_key.py`'s genuine two-sided pin (both sides assert against one *externally
computed* value, a SHA-256) as precedent -- but the `type_prior` version has no independent anchor,
so it inherited the shape of a real pin without the substance. I verified the current values do
match body-layer's real `profile_for` (ran it from `body-layer/.venv` against every copied type
string) -- the table is correct today, just unguarded against tomorrow.

**Required fix 2**: Stage 4 adds two genuinely new float fields parsed from the `.miz` file with a
bare `float()` and no `math.isfinite()` check -- `Coalition.bullseye` (feeds a world-model HTTP
call) and `Group.frequency` (feeds `BriefingFacts.friendly_flights`, carried into body-layer's
belief blob). This is the same category [[feedback_route_read_missing_isfinite_check]] already
tracks (that one was instance nine; this is at least the tenth) -- a `.miz` file is as much an
untrusted external boundary as a network field, and `root CLAUDE.md`'s "Sane values, always" names
this defect class explicitly. `_build_weather`'s qnh/temperature/wind/turbulence conversions carry
the same gap at lower priority (the raw field pre-dates this plan; this stage is the first consumer
to expose it as a typed, stored, eventually-printed value).

**Lesson for next review of a "copied table" pin**: the two existing memories already say exactly
how to check this (read the test's import block / classify `==literal` vs. `derived <= real_source`)
-- this instance is confirmation the pattern keeps recurring on *new* hand-copied vocabulary tables,
not a new lesson. Keep applying the existing check rather than assuming a docstring's claim that
something was "checked directly" means a test enforces it going forward.
