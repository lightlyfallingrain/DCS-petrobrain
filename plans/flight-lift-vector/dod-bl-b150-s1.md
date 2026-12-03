# DoD: BL-B150 Stage 1 only — "The lever is countered, in all flight"

Petrobrain is a hobby add-on for the DCS World flight-simulation video game. The Mi-24P, its
controls and its flight law checked here are simulated game systems; nothing in this report
concerns real hardware.

**Scope.** BL-B150 **Stage 1 only**. Stages 2–6 are not built and are not part of this check.
BL-B150 stays open after this DoD pass; it is not a milestone completion.

**Verdict scoped to:** tip `e076630f7861597a6c2bfde7e8cd0e8cd04d6048` on `fix/bl-b150-fast-break`,
fast-forwarded into this worktree from a stale `b5a448020ae572fa1e482a1f46fa74ba87aeb543` (HEAD was
a strict ancestor; clean tree; `git merge --ff-only` used, no manual merge). If the branch moves
past this sha, this verdict is stale.

## Code Quality

Diff against `main` (merge-base `b5a448020ae572fa1e482a1f46fa74ba87aeb543`) touches only
**aircraft-layer** code (`dcs-export/Petrobrain/flight_control.lua`, `flight_profile.lua`, three
test files, `CLAUDE.md`) plus plan/roadmap/agent-memory/docs files. **body-layer is untouched**
(only its `ROADMAP/BL-B150.md`/`BL-B151.md` entries, no `src/`), so per the task scope only
aircraft-layer's full suite runs.

Tools: `/Users/sg/Code/DCS-petrobrain/aircraft-layer/.venv/bin/{ruff,mypy,pytest}` (this worktree
has no venv of its own), run from inside this worktree's `aircraft-layer/`.

| check | result |
|---|---|
| `ruff format --check src tests` | 92 files already formatted |
| `ruff check src tests` | All checks passed! |
| `cd aircraft-layer && mypy src` | Success: no issues found in 29 source files |
| `pytest tests -q -n auto` (PYTHONPATH=src) — **full suite incl. `slow`** | **1802 passed, 1 xfailed** in 20.62s — matches Reviewer's own stated baseline exactly |
| `luac5.1 -p` on every touched `.lua` file | all syntax-clean |
| debug output / TODO/FIXME introduced by this diff | none (`grep` over the diff's added lines) |

**Tested tree's sha:** `e076630f7861597a6c2bfde7e8cd0e8cd04d6048` (aircraft-layer). A merge whose
tree matches this sha can skip its own full run.

No unhandled errors/panics in data paths beyond the one pre-existing, tracked item below (AC-B24).
No debug output or TODO left by this stage. No leftover debug code introduced.

## Scope & Correctness

- Matches `plans/flight-lift-vector/plan.md`, "BL-B150 — fast breaks", **Stage 1** exactly: the
  collective→stick counter table, the raise lag (`u_c_lag`), the stick lead/trim-pending split,
  the lowering bound, and no behaviour from Stages 2–6. Confirmed by reading the diff against the
  plan section and against `implementation-bl-b150-s1.md`'s own "Files Changed"/"Choices where
  the plan was open" — every choice made where the plan was silent is disclosed and justified
  there (owed-raise state shape, lowering-vs-raise reversal handling, rank-1 interaction, late
  trim timing, lowering-bound posture, `power_limited`/stop-detection reads).
- No unplanned scope added: Reviewer traced every named site (break hold, calibration, floor,
  anti-windup, RPM ease, blade stall, one-way window, release/take) and found nothing beyond the
  plan's own stated surface. Security independently reached the same conclusion from the diff
  alone.
- No `CLAUDE.md` invariant violated. "Sane values, always" is the one most load-bearing here: new
  states (`stick_lead`, `stick_trim_pending`, `u_c_lag`) are clamped to the physical lever/stick
  travel envelope every step (confirmed by Reviewer Q3, Security, and Performance independently);
  the lowering-rate bound and rank-1 guard interaction preserve the stated priority order
  (controllability/rank-1 first). One **pre-existing, not-widened** gap against this same
  invariant is tracked, not fixed here — see "Not required, tracked" below.
- All new/modified files staged: confirmed (`git status --porcelain` clean after the fast-forward
  and after this report's own edits — see below).

## Testing

- Core logic (the counter table, the raise lag, the lowering bound, the lifecycle at rank-1/
  take/release) is covered by the altered and new unit tests in `test_flight_control_law.py` and
  `test_flight_control_law_s14_2026_12_01.py`, per `implementation-bl-b150-s1.md`'s own table.
- Tests are meaningful, not decorative: Reviewer independently reproduced every implementer-stated
  numeric claim by mutation (not accepted on the implementer's word) and all matched to printed
  precision. The main-loop addendum additionally re-ran the altered tests with a genuinely
  *coupled* plant (`stick_per_uc` = −0.1/−0.2/−0.29) against the law both before and after Stage
  1, confirming the counter-off test posture is the plant's own zero-coupling artifact, not a
  hidden defect (see "Not testable in DCS" below for what that coupled run does and does not
  prove).
- No existing tests broken: full suite 1802 passed/1 xfailed, same as Reviewer's own baseline; the
  tests the implementer rewrote are rewritten for a stated, reviewed reason (table above in
  `implementation-bl-b150-s1.md`), not silently weakened — Reviewer confirmed this directly
  (Question 1).

## Documentation

- `review-bl-b150-s1.md`: **APPROVED, no required fixes.** Four Optional Refinements (plan-table
  caveat, lever-position-delay-on-reversal documentation, AC-B24 backlog filing, a future Card B
  row) — none required, all either addressed (AC-B24 filed) or deferred to a later stage by the
  Reviewer's own call.
- `security-bl-b150-s1.md`: **APPROVED, no required fixes.**
- `performance-bl-b150-s1.md`: **APPROVED — MONITOR** (no required fixes; the Lua 5.1 200-local
  compile ceiling growth is tracked against existing backlog items `[[BL-B147]]`/`[[BL-B151]]`,
  re-check point set for after Stage 2).

**Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/flight-lift-vector`):

- The script's `awk` only inspects the **first** "Decisions Requiring User Input" section in
  `plan.md` (stops at the next same-or-higher heading), so the only ids it mechanically checks
  against this directory's literal `implementation.md` are **U1–U8** — a much earlier
  (LV-0/LV-1/LV-2/LV-3) decision batch, already built and merged to `main` long before this
  branch. It does **not** reach BL-B150's own U54/U56/U59.
- Found U1–U4, U6, U7 **mentioned nowhere** in `implementation.md` despite the plan text itself
  already saying where each was built ("Built as LV-1 above", etc.) — a pre-existing documentation
  gap, not introduced by BL-B150. **Fixed as part of this DoD pass**: added a short "Ledger
  accounting" section to `implementation.md` restating where each (U1, U2, U3, U4, U6, U7) was
  built, closing the mechanical gap (U5/U8 were already findable). Re-ran the script after the
  edit: **exit 0**, every id now resolves. No code changed; documentation only.
- **BL-B150's own decisions, checked by hand** (not reachable by the script): **U54** (bank cap
  easing to 30°) and **U59** (smaller roll-in drop at 250) are Stage 3 work — correctly not built
  in Stage 1, named in the plan as Stage 3 items. **U56** (nose-up rate bound, "in all flight") is
  Stage 2 work — correctly not built in Stage 1 either. All three are deferred to a named stage
  (3, 3, 2 respectively), not silently dropped.

**Non-obvious behaviour explained**: `implementation-bl-b150-s1.md`'s "Choices where the plan was
open" (7 items) covers every place the plan was silent; Reviewer's Questions 2–4 independently
traced the `u_c_lag` lifecycle, late-trim/lead-decay/NaN/bit-exactness, and the pre-existing
non-finite-rate path end to end. No further `notes/` topic file needed beyond what is harvested
below — the per-decision reasoning already lives in the implementation notes and the review.

`aircraft-layer/CLAUDE.md` is current (the `flight_control` paragraph names BL-B150 Stage 1
explicitly, with its own mechanism summary). `body-layer/ROADMAP/BL-B150.md` is current through
"Stage 1 built and reviewed... Next: performance and security, DoD, Card A" — updated by this DoD
pass with the DoD/Card-A/open-question entry below.

## Security

`plans/flight-lift-vector/security-bl-b150-s1.md` exists and is **APPROVED**. No findings
requiring a fix; confirms AC-B24 (filed by Reviewer) is not widened by this stage.

## Not required, tracked (not fixed here)

**AC-B24** (`aircraft-layer/ROADMAP/AC-B24.md`, filed 2026-12-03 by Reviewer): `law_clamp(v, lo,
hi)`'s two comparisons are both false for NaN, so a non-finite `u_c_rate` still reaches `u_c`
itself — pre-existing, confirmed by both Reviewer and Security as not widened by Stage 1 (every
new reader of `u_c`/`u_c_want` was already reading bare `state.u_c` before this stage and would
have been identically poisoned). Correctly left unfixed in Stage 1: a real fix means auditing
every upstream source of `u_c_rate`, well beyond "the lever is countered with stick." Tracked, not
silently dropped.

## Acceptance boundary — what Stage 1's fixtures structurally cannot reach

The toy-plant unit suite has **zero collective→pitch coupling by default**
(`stick_per_uc = 0.0`), so most of the altered tests run with the counter switched off inside the
test — they can prove the counter's *bookkeeping* (lag, owed-travel, rank-1 interaction, NaN
posture, bit-exactness) is correct, but they cannot by themselves prove the counter *actually
counters* a real nose response, because the plant they run against has no nose response to
counter. The one coupled test (`test_the_lag_does_not_ring_the_vertical_loop`,
`stick_per_uc = -0.25`) and the main-loop addendum's four-coupling re-run both show *that* a
coupled plant still passes and does not ring — but the plant's coupling values (0, −0.1, −0.2,
−0.29, −0.25) are first-cut sanity numbers, not measured from DCS. **None of this is, or can be,
a measurement of the real aircraft.** The things this stage's own plan names as unmeasured and
only checkable by a real flight: the counter's size in a sinking raise at 245 km/h and above, the
lowering-rule sign below 50 km/h, and the ~0.4 s/~5 m protective-raise delay cost (currently
verified only in toy-plant unit tests, never against a flown scenario at all — Reviewer's own
Optional Refinement 4). Card A below is exactly the live check for the part a fixture cannot
reach: whether the pilot actually feels the counter as intended, not whether the bookkeeping
behind it is internally consistent.

## Acceptance Testing Plan: BL-B150 Stage 1 — "The lever is countered, in all flight"

**Goal:** verify the new collective→stick/pedal counter feels right across ordinary (non-break)
flight, with no new nose bob and the sortie-12 regression case gone.

**Prerequisites**
- [x] Type-checked and importable (`cd aircraft-layer && .venv/bin/mypy src` — pass, 29 files, run
  above)
- [ ] Deploy `fix/bl-b150-fast-break`'s `Export.lua` + `Petrobrain/` to the DCS box (your usual
  copy script) and restart DCS so the new Lua loads.

**Test Cases** (Card A, published below) — six rows: the sortie-12 250↔150 regression, a climb
with a simultaneous speed change, altitude steps at three speeds, a descent/level-off, a hover
departure/return (unchanged-from-LV-3 baseline), and left/right breaks at 150/200 km/h only (not
the fix — Stages 2/3 untouched).

**Edge Cases to Probe** — a lowering above 150 km/h is *expected* to still show a brief nose-up
(Stage 2's rank-1 nose-rate bound is not built yet); the card asks the pilot to note degrees/
duration rather than treat it as a failure.

**Pass Criteria** — all six rows produce the card's stated expectation and no row regresses from
the prior LV-3/sortie-12 baseline; A6 is a baseline reading only, not a pass/fail on the
fast-break defect itself (that is Stages 2/3's job).

**Card published:** <https://claude.ai/artifact/SLJFE6gth3YnauAYdhdUoX> (branch
`fix/bl-b150-fast-break` named on the card itself).

Acceptance testing is **PENDING (live)** — this is a sortie the user cannot perform from this
session. Per root `CLAUDE.md` "Workflow" (batched live testing, 2026-10-26), this does not gate
the work: the card is published, `#needs-flight` recorded on `body-layer/ROADMAP/BL-B150.md`, and
I am proceeding to the harvest/commit step without waiting for the flight.

## Open items — what blocks the merge

Two different things are open here, and they do **not** carry the same weight:

1. **Card A (live flight) — does not block.** `#needs-flight` on `body-layer/ROADMAP/BL-B150.md`.
   Normal batched-testing posture: the work merges, the flight happens later, and a "no" comes
   back as sortie feedback rather than a reopened DoD.

2. **The ~107 m question — blocks the merge, and it is not DoD's to answer.** Review's
   main-loop addendum (coupled-plant re-run, counter on, `stick_per_uc = -0.1`) found the U52
   break scenario topping out at **106.7 m** against a 95 m bound in one coupling — a toy-plant,
   first-cut-plant number, not a DCS measurement, explicitly re-measured in Stage 3 per the plan
   (U52 is superseded for breaks, §3.1). The user accepted **77–82 m** near a 50 m floor on
   2026-12-01 (U52, as it stood then, before BL-B150 superseded it). Whether up to about **107 m**
   near the 50 m floor is acceptable *until Stage 3 re-measures it against the real aircraft* is
   an open user decision — not something this DoD pass can settle, since it is a judgment about
   an acceptable interim height loss near the ground, not a mechanical check. **The merge should
   wait for that answer**, per the task's own framing of this check; this report does not treat
   DoD PASSED as authorization to auto-merge while that question is open.

**Nothing else is open and blocking.** Review/Security/Performance all APPROVED with no required
fixes; the accepted-items-ledger gap was a pre-existing documentation issue, fixed in this pass;
AC-B24 is correctly tracked, not fixed, and not newly introduced.

## Clearing-condition check (retro 2026-10-17 rule)

The one deferred/accepted-debt item with a stated clearing condition is the ledger gap itself —
"mention U1–U4/U6/U7 in `implementation.md`, pointing at where each was built." Run and verified
above: the edit was made and the script re-run, exit 0. AC-B24's own clearing condition ("a real
fix means auditing every source of `u_c_rate`") is explicitly Stage-1-out-of-scope per Reviewer/
Security's own account, not a condition this pass could or should execute. The ~107 m question has
no stated clearing condition of its own beyond "Stage 3 re-measures it" — nothing to run yet.

## Knowledge harvest

`notes/feedback-control-law-design.md` — two new bullets added (checked against the file's
existing content first; both are new, not duplicates of what was already there):

1. A toy plant with zero cross-axis coupling cannot test a cross-axis counter — turning the
   counter on in that plant looks like a regression (an unmotivated disturbance with nothing to
   correct), not a pass. General shape for trusting any cross-axis-compensation test.
2. An anticipatory ("lead") term can be built by delaying the followed output rather than
   extrapolating the leading one, whenever the same controller already decides both signals
   (BL-B150's stick-leads-the-lever mechanism).

No new topic file needed; `feedback-control-law-design` already existed and fit both.

**Recurring-fix pattern check:** Review, Security and Performance all reported **zero required
fixes** for this stage, so there is no required-fix category to check against prior occurrences
(`memory-search.py -r dod` was run with terms from this stage — "no required fixes", "NaN clamp
finite", "non-finite NaN downstream" — only one unrelated hit, a 9K113 field-of-regard pattern).
No process-debt signal to raise from this pass.

## Summary

- **DoD mechanical checks: PASSED** (aircraft-layer format/lint/type/full-test/Lua-syntax all
  clean; no debug output or TODOs introduced; scope matches plan; all required fixes — there were
  none — addressed; accepted-items-ledger gap found and closed; AC-B24 correctly tracked not
  fixed; all files staged, clean tree after this report's own edits).
- **Acceptance testing: PENDING (live).** Card A published, `#needs-flight` recorded.
- **Merge: should wait** on the open ~107 m question above — not a DoD failure, a judgment call
  only the user can make, on explicit instruction for this check.
- Tested tree's sha: `e076630f7861597a6c2bfde7e8cd0e8cd04d6048` (aircraft-layer only touched).
