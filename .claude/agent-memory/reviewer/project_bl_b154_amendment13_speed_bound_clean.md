---
name: project_bl_b154_amendment13_speed_bound_clean
description: BL-B154 amendment 13 (Stage 6, 280 km/h speed-goal bound, D13-1/D13-2/D13-3) approved clean on review; one function/three readers pattern and its non-finite fallback traced end to end
metadata:
  type: project
---

Amendment 13 (`plans/flight-law-one-law/plan.md` 1.23, U103 answered yes 2026-12-11) built the
280 km/h speed-goal bound as one pure function (`M.speed_goal_bounded`) read by exactly three call
sites in `flight_law_one.lua` (`step_references`, `init_at_take`, `step_bands`), plus a
speech line in body-layer's `flight_authority.py` gated on the same `MAX_IAS_KMH` and a new
tunable, `TAKE_OVER_CAP_SAID_KMH`. Reviewed clean: `plans/flight-law-one-law/review-stage1-
amendment13.md`.

**What made this straightforward to verify**: the implementer's own build record
(`implementation-stage1.md`, "Amendment 13 build") pre-named every deviation from the plan's
literal text and pre-flagged two loose ends itself (a stale `bench/stage6_toy.lua` field name
`st.lines` vs the real `state.dbg_lines`, and an existing test's docstring made inaccurate by the
new speech branch). Grepping those two against the actual diff confirmed both were real but
harmless (the stale bench field is never printed; the stale docstring's own test still passes
because its case has a missing measured speed). Worth noting as the positive case of
`implementer.md`'s self-reported "Notable Discoveries" section actually doing its job — nothing
here needed independent discovery, only independent confirmation.

**One live discrepancy found, not implementer-flagged**: the build record claims
`test_flight_authority.py` had "128 passed"; a live `pytest tests/test_flight_authority.py -q`
run here collects and passes 126. Harmless (full-suite and `fast-tests.sh` both still green) but
a reminder that a build record's own numbers are a claim, not a fact — [[feedback_verify_state_
not_the_account_of_it]] applies to the implementer's test counts too, not only to plans/markers.

Link: [[project_bl_b154_amendment12a_speed_lift_mutant_gap]], [[project_bl_b154_amendment9_
ground_ahead_approved]] — same amendment-review shape across Stage 6.
