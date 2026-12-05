# BL-B154 amendment 6 review (1.16, height changes)

DCS World video game add-on: Petrobrain flies the simulated Mi-24P in DCS World for the player's AI
copilot; nothing here controls real hardware.

Reviewed: `feature/bl-b154-one-law`, `5c26165b..28032f94` (5 commits), against
`plans/flight-law-one-law/plan.md` section 1.16 (1)-(8), Diagram 10, Part 2 U81-U85 (user,
2026-12-05: *"diagram accepted. Questions - as recommended."*), `implementation-stage1.md`'s
"Amendment 6 build" section, `review-stage1-amendment5.md`, `alignment.md`'s amendment-6 plan check
and whole-plan check, and `docs/acceptance/2026-12-05-bl-b154-card2-flight.md`.

## Review Summary

A tightly scoped, five-file diff (plus tests and tooling): removes the one law's fixed collective
floor (D6-1), moves the height clock's lead quantity from climb rate to height itself (D6-2), adds a
lift-row look-ahead term (D6-3), gives the toy a matching lift loss by default (D6-4), and extends
the trace/debug-key/replay tooling (D6-5). Every code claim in the implementer's account was checked
directly against the diff and the running tests, not taken on trust:

- **`routine_collective_min` scoping.** Confirmed by `git diff` that `flight_control.lua` and
  `flight_desired.lua` have zero changes in this range, and by `grep` that the constant's only two
  readers left in the tree are its own definition (`flight_profile.lua:926`) and today's law
  (`flight_control.lua:2490`) — `flight_law_one.lua` no longer names it anywhere. Test (am)
  (`test_am_the_one_law_does_not_read_routine_collective_min`) sets it to -0.2 in the *shared*
  profile and asserts the one law's 1000+ step-for-step writes over a descent that goes below -0.2
  do not move while today's law's pinned digest (`test_flight_control_one_law_seam.py`) does not
  move either — a mutation test, not a count, exactly the shape the project's own memory
  (`feedback_check_for_an_existing_general_mechanism_before_scoping_a_new_one`,
  `cap-change-can-silence-a-downstream-limit`) asks for.
- **The height clock reads height, not rate.** `ahead_of(nx.ref_h.x, h_meas, nx.ref_h.v, e_h,
  false)` → `wait.h = M.wait_factor(nx.dbg_gap_h, cfg.lead_height_m, wait_from)`, read directly at
  `flight_law_one.lua:1182-1183`. This matches the plan's `gap_h = (x_ref_h - h) * dir` formula
  exactly. `lead_height_rate_mps` is gone from the profile and from `ONE_LAW_KEYS`. Test (an) checks
  the clock at 4, 4.5, 5 m and with the aircraft in front; a missing/NaN/±inf height gives clock 1,
  `dbg_gap_h` nil, and (traced through `step_wanted`) no `k_alt_error` term — `nx.height_meas` stays
  nil so that term's own `if finite(...)` guard skips it, while `nx.ref_h.a` (the plan's own
  acceeleration) still applies at `wait.h = 1`, matching "as today."
- **The lift-row look-ahead is additive on top of the floor's bound, not a side channel.** Traced
  `a_u` through `step_wanted`: the floor's `a_lo` override happens before `M.share_lift`, and the
  final `u2` (after sharing and the floor) is what's returned as `a_u` and read as `inp.a_u`'s
  comparison target in the lift row at `flight_law_one.lua:1461`. `nx.dbg_lift_ahead` is computed
  unconditionally (`lift_ahead(inp.ias_kmh, cfg)`) but used only inside the lift row's weight-1e-4
  error term, never writing back into `nx.dbg_a_u`, `a_need`, or any other rank-1/rank-2 quantity.
  This is the same ordering `alignment.md`'s "interaction 2" already verified; I re-derived it
  independently from the code rather than re-reading the plan check's conclusion.
- **Sane values.** `M.lift_ahead` returns 0.0 on a non-finite or missing IAS before touching
  `interp`, and clamps the result to `[0, lift_ahead_max]` (0.5) — the row never asks more than 1.5x
  the already-bounded wanted acceleration. `wait_factor`'s own `finite` guard (unchanged) treats a
  non-finite `ahead` as "nothing to wait for" (clock 1), never as zero or as "on the plan." The new
  debug keys (`lead_height_m`, `lift_per_vs_scale`, `lift_ahead_s`) are refused when `not
  finite(value)` and when out of range by the existing `debug_api.lua` check (verified: `1e999` is
  refused for `lead_height_m` in `test_card_3s_lift_term_can_be_switched_off_and_nothing_past_its_
  range`). No float parsed from outside the process reaches the law without this check.
- **The bottom-stop question.** With no fixed floor, the collective *can* reach -1 in a routine
  descent if the per-aircraft lift loss turns out high (bench: both stops reached for a moment at
  0.9 /s). This is not a violation: the plan's own table (5) and the implementer's test (am) show
  the *sink itself* stays bounded by the plan's 8 m/s descent cap through every one of these cases
  — the goal-level limit, not the control position, is what prevents the sortie-12 "pinned at the
  stop with 10+ m/s of sink" shape. The reviewer-supplied framing in the dispatch ("bounded by the
  plan's 8 m/s ceiling plus the 0.4 /s pace alone") undersells the stack a little — D6-2's wait and
  D6-3's anticipation are both load-bearing too, per the plan's own table (5) and the
  whole-plan check's interaction 3 — but the conclusion (no unbounded demand reaches the aircraft)
  is correct and tested.
- **Debug-key whitelist.** 18 keys total in `ONE_LAW_KEYS`, 3 new (`lead_height_m` 2-10,
  `lift_per_vs_scale` 0-2, `lift_ahead_s` 0-0.8), matching `test_every_one_law_key_names_a_profile_
  number_inside_its_bounds`'s updated count (15 → 18) and the shipped profile values sitting inside
  those bounds.
- **Tuning practice.** Every new constant lives in `flight_profile.lua`'s `one_law` block outside
  body-layer, where the X-T26 loader does not exist (confirmed: `gq.sh` turned up no tuning
  mechanism outside `body-layer/src/tuning.py`). The implementation note names each one as wanting
  the mechanism, which is the correct answer per root `CLAUDE.md`'s "Outside body-layer the loader
  does not exist" rule — not a gap.
- **xfails.** Zero `xfail` decorator lines changed in the diff (`git diff ... | grep -c
  'pytest.mark.xfail'` = 0); the two numeric values quoted in xfail reasons that moved with the
  toy's loss ((aa) 41.26→41.18 deg; (aa) on the slower nose, 6.24 deg vs the stale 7.06/7.83) are
  exactly as the implementer described, confirmed by reading the diff hunks directly.
- **o5's window.** The 60 s measurement is kept beside the new 90 s one with a comment explaining
  why both exist (pre- vs post-D6-4 collective-stop timing); nothing was deleted, only extended —
  satisfies the pruned-comment check (a durable measurement was not dropped).
- **Pruned comments.** Two blocks changed next to changed code: the `step_references` header
  (removed a stale parenthetical about the height clock reading the rate) and the profile's lead
  comment (replaced a one-line pointer with a full first-cut rationale for `lead_height_m`, bench
  numbers included). Neither removed a dated measurement or an untested edge case — the edge cases
  (bench numbers, speed dependence) all reappear in the new comment or in a named test.
- **Replay tool.** `lift_fit`'s 3x3 solve and `_fastest`'s rate check both guard their own division
  (span ≤ 0 → `None`, singular pivot `< 1e-12` → `None`) before dividing. `mypy --strict` passes on
  it by name as the subproject's `CLAUDE.md` requires.

## Checks run

- `ruff format --check` (aircraft-layer src/tests/tools): pass, 103 files.
- `ruff check` (aircraft-layer src/tests/tools): pass.
- `cd aircraft-layer && .venv/bin/mypy src`: pass, 31 files, no issues (strict).
- `.venv/bin/mypy --strict tools/replay_one_law.py`: pass, no issues.
- `luac5.1 -p` on the five changed Lua files (`flight_law_one.lua`, `flight_profile.lua`,
  `debug_api.lua`, `Export.lua`, `tests/one_law_toy.lua`): all pass.
- `.claude/scripts/fast-tests.sh aircraft-layer`: smoke + 48 targeted files, **1955 passed, 10
  xfailed** — matches the implementer's own reported numbers exactly.
- `test_flight_control_one_law_seam.py` (today's law's pinned digest) run explicitly: 12 passed.

A worktree-missing `.venv` was bridged with a temporary symlink to the main checkout's
`aircraft-layer/.venv`, used only for the checks above and left for the harvest step to remove
before commit (per the task's instruction).

## Required Fixes

None.

## Optional Refinements

- The task's own framing of what bounds a routine descent ("the plan's 8 m/s ceiling plus the
  0.4 /s pace alone") is a simplification worth not repeating verbatim in future dispatches — the
  plan's table (5) names five cooperating bounds (the goal cap, its build-up rate, the wanted-
  acceleration cap, D6-2's wait, D6-3's anticipation), and `alignment.md`'s interaction 3 already
  traces all five. Not a code issue; purely a note for whoever writes the next card's dispatch text.
- `lead_height_m` (5 m) is one number at every height, and is the user's whole ±10% tolerance at the
  50 m floor — `alignment.md`'s plan check already raised this as a question for the user (not a
  finding) about whether Stage 4's ground card will fly a height change that low. Worth keeping that
  question live rather than letting it go quiet once card 3 passes at 500 m.

## Verdict

APPROVED

## Review Confidence

Full read. All five changed Lua/Python files in the `5c26165b..28032f94` range were read in full
against the plan text; the implementer's key numeric and scoping claims (digest independence, the
height-clock formula, the lift row's ordering relative to the floor, the xfail-count/value changes,
the key-count change, the toy loss default) were each verified directly in code or by running the
test suite, not accepted from the implementation note alone. The deeper interaction analysis
(D6-1/D6-2/D6-3 against the sortie-12 lurch, against `a_need`/rotor RPM/the collective-stop sharing,
against U80's speed cap) was done by `plan-aligner` in `alignment.md` before this build; this review
re-derived the two highest-value pieces of that analysis independently from the code (the floor-
then-lift-ahead ordering, and the module-independence mutation test) rather than re-trusting the
plan check's conclusions wholesale.
