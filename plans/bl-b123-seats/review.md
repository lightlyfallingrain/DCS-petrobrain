# BL-B123 — Pilot and copilot seats: review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the seats, the 9K113 and attack runs named below are simulated Mi-24P cockpit systems, not
real hardware.

Reviewed: `feature/bl-b123-seats`, tip `0e0fe6f300208f245c16beacfdef5c414ffbdcc8`, against base
`8add838b` (plan-final). The tip was held by another worktree (`/Users/sg/Code/DCS-petrobrain-bl-b123`,
clean, at the exact tip) throughout this review — used directly for the checks and diff reading
instead of a detached `git archive` snapshot once confirmed clean and at the right commit.

### Review Summary

Stages 1-6 implement exactly what `plan.md` describes, with the two main-loop amendments (U4's
Stage 3 rework, the Stage-2 widening to the three extra hardcoded `COCKPIT_MASKS[STATION_CO_PILOT]`
reads) carried through consistently. Every new parameter (`run_once`'s `seat`,
`check_visibility`'s/`_no_look_cause`'s/`_current_alignment`'s/`decide`'s/`query`'s/`ContactStore.
tick`'s `station`, `advance`/`_sequence_for`'s `role`) defaults to today's value, confirmed by
reading each gate's condition rather than taking the plan's or implementation.md's word for it —
the default (player in rear/pilot seat) case is genuinely a no-op throughout. `ruff
format --check`, `ruff check`, and `mypy --strict` all pass; the real full test suite (run via
`.claude/scripts/fast-tests.sh --full body-layer` from the branch's own worktree) is 4163 passed, 4
xfailed, and the fast/targeted subset (`fast-tests.sh body-layer`, no `--full`) is 3854 passed, 4
xfailed, confirming item 7 below.

Point-by-point against the task's focus list:

1. **Default case byte-identical** — confirmed. `player_seat is None` or `"pilot"` →
   `seat="copilot"`; every new keyword defaults to the matching copilot/co-pilot value; the Plan
   Aligner's own "Default-case check" independently reached the same conclusion and this review
   re-verified it by reading the gate conditions directly (`seat != "copilot"`, `seat == "pilot" and
   has_controls`), not by trusting either log.
2. **Pilot-seat optics** — confirmed via `body.py`'s widened sight-not-ready cap
   (`... and (not head_will_be_free or seat != "copilot")` → caps to `BINOCULAR_OPTIC`) plus the
   unchanged BL-16 flying clamp (→ `UNAIDED_OPTIC`) running after it. Tests
   `test_run_once_pilot_seat_caps_sight_to_binoculars_not_flying` and
   `..._flying_still_caps_to_naked_eye` pin exactly this, matching U4.
3. **Bare "Unable." with no side effects** — confirmed for all five gated handlers
   (`observ_on`/`observ_off`/`point`/`launch`/`engage` missiles-branch). Each seat check runs before
   any state mutation (`observ_transition`, `_pending_confirmation`, target-resolution/task
   registration, or the launch handler's `self.aircraft_client` write). The launch test explicitly
   asserts `client.writes == []`; the engage test asserts `attack_run_transition`/`attack_run_weapon`
   stay `None` and no `attack_target` task is created; the point test asserts
   `_pending_confirmation is None`. These are mutation-sensitive assertions, not merely "returns the
   right string."
4. **Attack-run pause/resume gated on `seat == "pilot" and has_controls`** — confirmed in
   `drain_attack_run`'s `pilot_hands_busy` variable, reusing the existing scheduler-occupancy
   suppression branch (`state`, not `new_state`). Both the pause and resume cases are tested
   (`test_drain_attack_run_pauses_while_pilot_seat_and_flying`,
   `..._resumes_once_hands_are_free_again`), with the resumed line asserted equal to what would have
   printed had the pause never happened — a real behavioural proof, not a presence check.
5. **Fresh post-update seat read for the effector role, consistent with same-poll seat triggers** —
   confirmed. `body.py`'s `advance_effectors` call reads `crew_console.current_crew_state().seat`
   fresh, explicitly *not* the pre-poll `_crew_state_before_poll` the `flying` clamp deliberately
   uses one poll stale — documented in both the code comment and implementation.md's Notable
   Discovery 2, and caught originally by a real test going red
   (`test_seat_changes_fire_seat_copilot_then_seat_pilot`), which is exactly the kind of thing that
   is easy to get wrong silently. Good catch, well explained.
6. **Mechanism vs. placeholder-calibration commits separated; placeholder clearly marked** —
   confirmed via `git log`: `83971fb1` (Stage 2a, name only) → `d4459815` (Stage 2b, placeholder
   mask) → `4f8204a8` (mechanism: station threading). `_PILOT_MASK`'s comment explicitly says "**not
   measured**" and "Replace this whole block from a real rear-seat measurement; do not retune it
   from a screenshot," matching `_CO_PILOT_MASK`'s own established two-pass precedent (D6). This
   constant stays a bare module-level literal rather than going through `tuning.py` — consistent
   with `_CO_PILOT_MASK`'s own pre-existing precedent (cockpit-mask calibration data has never used
   the tuning mechanism), not a new gap this branch introduces.
7. **Test-count discrepancy (3455 → 3854)** — see Required Fix below. Confirmed by running both
   `fast-tests.sh body-layer` (3854 passed) and `fast-tests.sh --full body-layer` (4163 passed) from
   the branch's own worktree.

Scope and module placement match the plan's own Affected Files list plus the explicitly-logged
Stage-2 widening (three additional hardcoded reads in `contacts.py`/`attack_run.py`/
`crew_console.py`) — no drift beyond what implementation.md already names and justifies. No new
abstraction beyond what the plan called for; the `role`/`station`/`seat` threading follows the
exact "mirror `optic`'s per-poll-mutated shape" pattern the plan specified, not a new mechanism.
Type hints are complete and `mypy --strict` is clean. No float parsed from outside the process is
newly introduced here, so the `math.isfinite()` standing rule does not apply. No new spoken-input
vocabulary word is added (the new "Unable." reply reuses the existing closed-vocabulary
`_UNABLE_TEMPLATES`/`render_unable` mechanism), so the vocabulary/STT-prompt check does not apply.
No DCS-installation writes, no raw/generated datasets staged, no coordinate math scattered outside
its subsystem.

**Plan Aligner's Finding 1** (ASP-17V read-access traceability — no named `[[ID]]` home) was
explicitly addressed by the main loop with a line in `plan.md`'s Risks section stating it is
deliberately out of scope and why. Plan Aligner itself marked this non-blocking; this review agrees
it is adequately resolved for this branch, with the residual "no named ID" gap being the kind of
low-cost housekeeping item that does not block Stages 1-6.

### Required Fixes

- **`implementation.md`'s "Checks" section mislabels its test run as "pytest full suite" when it is
  the fast/targeted set.** It states: *"pytest full suite (`.claude/scripts/fast-tests.sh
  body-layer`, parallel via xdist): 3854 passed, 4 xfailed."* `fast-tests.sh` without `--full` is
  explicitly **not** the full suite — its own header says "smoke plus the tests that touch the
  changed files... Tests marked `slow`... run only in `--full`." Running `fast-tests.sh --full
  body-layer` from the branch's own worktree gives **4163 passed, 4 xfailed** — 309 more tests than
  the number the log calls "full." This matters because `implementation.md` is this project's
  decision log (root `CLAUDE.md`/reviewer.md both treat it as such), and DoD's own full-suite run is
  the one place this would otherwise go unnoticed until it mattered; a future reader skimming this
  log would wrongly conclude the full suite was already run and passed at 3854, when the real full
  count is different. Fix: correct the "Checks" section to name the fast/targeted run as what it is,
  and optionally add the full-suite number this review already obtained (4163 passed, 4 xfailed) if
  the main loop wants the record complete without waiting for DoD to re-derive it. This is a
  decision-log accuracy fix, not a functional defect — every actual check (ruff, mypy, both the fast
  and full test runs) passes either way.

### Optional Refinements

- **E9 (ASP-17V read access for Petrovich-as-pilot) still has no named `[[ID]]`** pointing at where
  it will actually be built, only a Risks-section sentence saying it is out of scope. Plan Aligner
  flagged this as non-blocking; leaving it as a one-line addition to `body-layer/ROADMAP/BL-B123.md`
  or a future backlog item would close the traceability gap cheaply, but nothing in Stages 1-6 is
  waiting on it.
- **The now-stale "3455" figure referenced in the review task's own brief** does not appear in the
  final `implementation.md` on this tip — if it was an earlier Implementer-run number superseded by
  3854, no action is needed; noting it here only so a future reader does not go looking for it in
  this branch's history.

### Verdict

APPROVED WITH MINOR FIXES

### Review Confidence

Full read — plan, explore-notes, alignment.md and implementation.md read in full; every changed
source file's diff read against the plan's Affected Files list and Co-moving Fields table; every
new/changed test read for mutation-sensitivity (side-effect assertions, not just return-value
checks); `ruff format --check`, `ruff check`, `mypy --strict`, the fast test run, and the true full
test run (`--full`) all executed directly against the branch tip (via the existing clean worktree
at `/Users/sg/Code/DCS-petrobrain-bl-b123`, confirmed at the exact expected sha before use) rather
than taken from either log.
