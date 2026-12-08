# Review: MI-8 (`mi-brief-prose`) Stages 0–3

Context: Petrobrain is a hobby add-on for the DCS World flight-simulation video game. Everything
reviewed below concerns a simulated mission file and a simulated Mi-24P crew; nothing here controls
real hardware.

Branch `feature/mi-brief-prose`, tip `ef5a80c4` (HEAD was `a4b98dab`, a strict ancestor; fast-forwarded
cleanly). Diff reviewed: `git diff 52fe5e53..ef5a80c4`.

### Review Summary

Stages 0–3 of `plans/mi-brief-prose/plan.md` (research note, briefing images, threat line,
relevance filter) are implemented faithfully against the plan, `explore-notes.md`'s "Goal check
answers" (the overriding word per the task framing), and the plan's own Invariants. The Implementer
measured the real CSAR mission's bytes rather than trusting the plan's worked table, found and fixed
one real defect the plan's literal wording would have shipped (base-proximity leaking back in as a
relevance signal, which the explore notes explicitly rejected), and correctly refused to invent a
fifth test to force the plan's table to match reality where doing so would have required reading
enemy position (no-omniscience). All three flagged deviations are judged below. Checks (ruff/mypy/
fast-tests, both subprojects) pass clean, matching the implementer's own report.

### Required Fixes

None.

### Optional Refinements

- **Ledger script found no `**Answered` line for U1–U4** (`.claude/scripts/accepted-items-ledger.sh
  plans/mi-brief-prose` returns "not yet answered... nothing accepted to check"). The plan's own
  "Decisions Requiring User Input" section states plainly that all four were "Settled 2026-12-08 on
  the recommendations below," and I confirmed by hand that U1 (`has_manpads`), U2
  (`PLAYER_BUBBLE_RADIUS_M`, copied+pinned), and U3 (`_LOW_ALTITUDE_CEILING_M = 800.0`) are each
  built exactly as recommended; U4 (fixed-target gap) is correctly out of scope for Stages 0–3
  (Stage 4, not started this pass). No behavioural gap — just a citation format the mechanical
  ledger tool doesn't recognize. Worth using the `**Answered` convention on future plans so the
  ledger script doesn't need a by-hand override (optional).

### Deviation judgments (as asked)

1. **Ground-start/parking/landing waypoints and sub-2-waypoint flights excluded from the
   operating-in-area / low-and-in-area tests.** Correct, and necessary — confirmed by hand-tracing
   the real Mi-26 (one waypoint, ground action, 904 m from ownship's route) and the Su-25 pair's wp0
   (815 m, "From Parking Area"): without this guard, *every* own-side flight based at the same field
   as ownship would read relevant through pure base proximity, which is exactly what the explore
   notes reject ("same base may launch very different flights - no"). The guard is scoped correctly
   (tests 3–4 only, never the order or shared-destination tests, which have their own reason to look
   at that same waypoint) and is isolated by its own test
   (`test_ground_action_waypoint_excluded_even_with_a_second_real_waypoint`).

2. **Su-33 CAP (3.3 km from own route, flying `Orbit`) reads `relevant=True`; the plan's worked
   table said `False`.** I agree with the main loop's reading: `True` is the correct output of the
   rule as the user actually stated it, not a defect. The plan's own Stage 3 test 3 ("operating in
   the area... altitude ignored entirely") is a direct implementation of the Q4 answer ("if something
   is operating continuously overhead, that gets in") and of Q3's bubble-radius framing ("if they
   operate within the player bubble range of expected player route/operation area, count them in").
   A CAP flight on a racetrack 3.3 km from the route, well inside the 10 km bubble, is squarely
   "operating continuously overhead" under the user's own words — and showing the pilot that a
   friendly CAP is loitering 3 km away is exactly the kind of situational-awareness fact the goal
   ("what would make sense from the pilot's perspective") wants surfaced. The plan's table was an
   architect's illustrative guess written before anyone measured the real geometry, not a second,
   narrower rule the implementation failed to honor — there is no written test anywhere that would
   produce `False` here without inventing a new, unstated fifth condition. Correctly resolved by
   trusting the measured bytes over the plan's narrative table (the project's own standing lesson,
   `feedback_verify_state_not_the_account_of_it`), and correctly left as an open, documented
   discrepancy rather than silently patched toward the plan's stated expectation.

   The companion Su-25 discrepancy (reads `False`, plan's amendment implied `True`) is also correctly
   resolved: the amendment's "~4 km from the pickup" measures the *target group's* actual position
   to the pickup, a distance this filter structurally cannot read without breaking no-omniscience
   (no code here reads an enemy group's position for relevance). Refusing to fabricate that distance,
   and reporting the gap instead, is the right call, not a shortfall.

3. **`is_relevant_flight` takes `flight_waypoints: tuple[FriendlyWaypoint, ...]` instead of a whole
   `FriendlyFlight`; `own_task_place` wired as `None` until Stage 4.** Both are sound, narrow
   simplifications within the stage's own scope. The geometry/order tests only ever need the
   waypoints — constructing a placeholder `FriendlyFlight` before the real one exists would be
   needless indirection, and nothing about the function's exported contract leaks mutable state or
   hides a wider dependency. `own_task_place=None` is explicitly Stage 4 scope (resolving the
   author's task text to a named place) per the plan's own Stage 3 text; the shared-destination test
   still works via its position-proximity fallback, and this is stated plainly in both the module
   docstring and `implementation.md`, not left to be discovered.

### Checklist verification

- **Player-facing correctness** — no omniscience leak: `filter.relevance` reads only own-side
  waypoint geometry/tasks; `threat_line`/`has_manpads` read only coarse enemy *type* data, never
  position or count (confirmed in `threat_line.py`'s phrase table and test coverage — no test or
  code path ever emits a raw unit type string or a count). Callouts/cockpit actions: N/A, this stage
  only derives stored facts, nothing user-facing is wired yet (Stage 6). Co-moving fields: plan
  states none introduced; confirmed — no new state machine, `RunState` untouched.
- **Non-finite floats** — no new float parse points in this diff (`mapResource`/`pictureFileName*`
  are string tables; group ids are int-checked with an explicit `bool` exclusion). `relevance.py`'s
  own geometry functions guard every coordinate/altitude they consume with `math.isfinite` before
  using it (`_finite_point`, the `isfinite` check in `_low_and_in_area`) — correctly defensive even
  though the upstream fields aren't new.
- **mypy --strict** — clean, both subprojects (45 mission-interpreter source files, 102 body-layer).
- **Provenance/confidence on mixed DCS+external features** — N/A this stage; no world-model-derived
  feature introduced (the `own_task_place`/MGRS wiring is Stage 6).
- **No claim about DCS internals without a `research/` entry** — `2026-12-08-pilot-brief-real-bytes.md`
  records every new byte-shape claim (image fields, `mapResource`, `Follow`/`AttackGroup`/`Orbit`
  task shapes, `Group.category`) against the real CSAR mission, plus the three measured
  discrepancies with the plan's table. Good practice, matches the predecessor plan's posture.
- **Coordinate transforms / coordinate math confined to the dedicated subsystem** — `relevance.py`'s
  point-to-polyline distance is plain planar geometry over DCS's own native x/y, not a projection;
  no world-model coordinate transform is touched by this stage.
- **No DCS install writes; read-only extraction** — unaffected; this stage only reads `.miz` zip
  members.
- **No `world-model/data/` staging** — N/A, not touched.
- **Tuning mechanism for new behaviour-affecting constants** — `PLAYER_BUBBLE_RADIUS_M` and
  `_LOW_ALTITUDE_CEILING_M` are mission-interpreter constants, not body-layer; per root `CLAUDE.md`
  ("Outside body-layer the loader does not exist"), the right answer is a named, documented literal,
  which is exactly what both are (each with a `#:` comment naming its source — a copied-and-pinned
  body-layer value for the first, `project_operating_altitude_envelope`'s own figure for the second).
  Not a tuning-mechanism gap.
- **Vocabulary/STT prompt agreement** — N/A, no voice command, phrasing, or slot word added by this
  stage.
- **Pruned comments** — checked the diff for deleted docstring/comment lines (see below); nothing
  load-bearing (a date, a verbatim user quote, a sourced measurement) was removed. The handful of
  "deleted" lines in the diff are docstring closers that got extended with more text immediately
  after, not content loss (confirmed by reading each: `crew_available.py`'s `kneeboard_images`
  correction is a genuine fix of a stale claim, not a deletion of a true one).
- **Accepted-plan-decision ledger** — see Optional Refinements above; U1–U3 built, U4 correctly
  named as Stage 4 (not started this pass).
- **Parallel-treatment grep check** — N/A; this plan does not claim parallel treatment across
  sibling files/channels for this stage range.
- **Scope fit** — matches Stages 0–3 exactly; `implementation.md` states Stages 4–6 are out of scope
  and not started, and nothing in the diff reaches ahead into Stage 4/5/6 territory (no
  `pilot_brief_page.py`, no `weapon_names.short_weapon_name`, no `FriendlyGround`).
- **Module responsibility** — `filter.relevance` (new) owns the geometry/order test, `schema.
  threat_line` (new) owns the sentence-building, `schema.briefing_facts` only wires `relevant` onto
  the existing `FriendlyFlight`/`FriendlyWaypoint` shapes it already owns. No responsibility
  misplaced.
- **Tests present and meaningful** — 25 tests in `test_filter_relevance.py` (boundary-exact synthetic
  cases per test, plus six real-CSAR-mission cases including the three documented discrepancies), 8
  in `test_schema_threat_line.py`, 3 for `has_manpads`, plus the cross-subproject pin test. Not
  decorative — each boundary test is at `RADIUS - 1.0`/`RADIUS + 1.0`, mirroring body-layer's own
  convention, and the real-mission tests assert the *measured* outcome rather than the plan's
  claimed one where they diverge.
- **No unnecessary abstraction/duplication** — `_parse_waypoint_tasks` duplicates (rather than
  imports) `miz/reader.py`'s private `_as_ordered_list` logic; justified in its own docstring (that
  helper is private to `miz.reader`) and is a small, contained duplication, not a pattern spreading
  across the codebase.
- **Performance/correctness regression risk** — none seen; `_point_to_polyline_distance` is O(route
  length) per waypoint checked, against route lengths in the tens, called once per other flight at
  build time, not a hot path.
- **New files staged** — confirmed via the merge's own file list (`git show --stat ef5a80c4`); all
  new source/test/research/memory files are present in the commit.
- **No debug code or stray TODOs** — none found in the diff.

### Verdict

APPROVED

### Review Confidence

Full read — plan, both alignment docs, explore-notes' "Goal check answers," implementation.md, the
research note, every changed source file in the diff, and the new/changed test files in full. Ran
`ruff format --check`, `ruff check`, `mypy --strict`, and `.claude/scripts/fast-tests.sh` for both
`mission-interpreter` and `body-layer` from a symlinked `.venv` (removed before finishing, never
committed) — all pass, matching `implementation.md`'s own report.
