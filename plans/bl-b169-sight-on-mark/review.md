# BL-B169 — review

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the 9K113 is a simulated sight.

**Self-review.** Reviewer role performed by the main loop under `/non-agentic-workflow` — the same
session that wrote the code. Mitigation: reviewed from `git diff main..HEAD` and the plan as
written, checklist walked item by item; the independent read a fresh agent gives is missing.

## Pass 1 — 2026-12-17 (tip `d64e5aa4` + Stage 3 + report)

### Review Summary

Scope matches plan Amendments 1–3 (D3–D6, D10–D12); superseded D1/D2/D7/D9 correctly not built.
Ledger: U1, U2, U3 each traced to a built stage in `implementation.md`. Checklist:

- **Player-facing correctness** — sight masked while caged / out of reach (`decide`), ATGM lock
  exempt; box legs aim at the mark's ground (`box.height_m`), gimbal filter reused; out-of-reach
  remainder to binoculars. Call-site check: `search_box` survives `_resolve_sector_scan` (fixed-look
  branch returns the plan unchanged) and nothing replaces `self.scan_plan` before the legs are
  built (`_apply_active_gaze` writes the perception source's plan, not the runner's) — so D11 is
  live, not only unit-true.
- **No omniscience** — the box comes from the mark (pilot/belief), unchanged `scan_point` path.
- **Floats from outside** — none new.
- **Tuning** — `POINT_READY_TIMEOUT_S` re-tuned via `tuning.real`; rendered `defaults.toml` read:
  first sentence states what it does and the dangerous direction; range 5–60. No coupling.
- **Vocabulary** — no new spoken command or slot word; "Recommend observ on." is Petrovich's output.
- **Pruned comments** — `[[BL-B80]]` block: the lamp/one-poll-lag explanation moved with the code,
  no date/quote/measurement lost; `_sight_commanded_sector` sentence replaced because it became
  false.
- **Checks** — ruff, mypy strict, `fast-tests.sh body-layer` pass (one pre-existing timing flake,
  reported in `implementation.md`).

### Required Fixes

- **R1 — the `sight_usable` wiring in `run_once` has no test.** Every new test exercises `decide`
  or the sweep helpers directly; nothing checks that `run_once` passes `False` while the gyros
  align, `False` for a commanded mark wholly outside the gimbal, and `True` once aligned with the
  mark in reach. A wrong variable there (e.g. `observ_observed` instead of `head_will_be_free`)
  passes the whole suite and breaks U3 and D12 in flight. Add a runner-level test (spy on
  `decide_optic`, as `test_run_once_passes_the_three_legs_own_near_far_pairs` spies the sweep).

### Optional Refinements

- `marks.lua` header comment: one re-wrapped line runs past the file's width — cosmetic.
- Backlog line for the immediate-`look`-while-aligning gap (implementation departure 2) and the
  racy `test_crew_text_poll_loop_survives_a_raising_poll_and_keeps_going` — so neither is lost.

### Verdict

NEEDS REVISION (R1).

### Review Confidence

Full read of the source and rule diff; tests read for what they assert.

## Pass 2 — 2026-12-17 (tip `09290a29`)

- **R1 fixed**: four `run_once` tests spy `decide_optic`'s `sight_usable` — aligning → `False`;
  aligned, full scan → `True`; aligned, mark ahead → `True`; aligned, mark behind → `False`.
  Mutation-checked: passing `True` unconditionally fails two of them; using `observ_observed`
  instead of the alignment-aware value fails one. Source restored after the check.
- Optional refinements taken: `marks.lua` comment re-wrapped; `[[BL-B170]]` filed for the
  immediate-`look` gap and the racy poll-loop test.
- Fix diff read in full; no new behaviour beyond tests, a comment and a backlog entry.

### Verdict

APPROVED.

### Review Confidence

Full read of the fix diff.
