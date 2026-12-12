# BL-B123 — Pilot and copilot seats: Definition of Done

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the seats, the 9K113 and attack runs named below are simulated Mi-24P cockpit systems, not
real hardware.

**Scope: `feature/bl-b123-seats`, Stages 1-6. Tip verified `fa8c80c4faa5e6a42ef4b144113a88f5bc0c7157`
(full sha of the `fa8c80c4` the dispatch named) — fast-forwarded cleanly into this worktree from
`6bfc5c4c` (a strict ancestor, clean tree). This verdict is scoped to that commit; if the branch
moves after this report, the verdict is stale and needs re-running.**

## Code Quality

- **Subprojects touched, derived from the diff, not from memory**: `git diff --name-only
  8add838b fa8c80c4` touches only `body-layer/` (18 source/test files) plus `plans/`,
  `docs/acceptance/` not relevant here, and `.claude/agent-memory/`. **body-layer is the only
  subproject requiring checks.**
- `ruff format --check body-layer/src body-layer/tests`: pass (257 files already formatted).
- `ruff check body-layer/src body-layer/tests`: pass, no findings.
- `cd body-layer && .venv/bin/mypy src`: pass, 104 source files, strict.
- **Full suite** (`.claude/scripts/fast-tests.sh --full body-layer`, parallel via xdist, run by
  this DoD pass from inside the worktree, not taken from any log): **4163 passed, 4 xfailed**,
  152.16s. Matches Reviewer's own independently-run figure exactly. The fast/targeted subset
  (no `--full`) gives 3854 passed, 4 xfailed — the gap (309 tests) is exactly the Required Fix
  Reviewer already caught and the main loop corrected in `implementation.md` (commit `dff66252`).
- No TODO/FIXME/debug `print`/`pdb`/`breakpoint` introduced by this branch's diff (grepped).
- No new bare `except:`/`except Exception:` introduced by this branch's diff (grepped).
- No unhandled errors in data paths: every new seat gate runs before any state mutation
  (confirmed independently by Reviewer, Security, and this pass reading the same five handlers).

## Scope & Correctness

- Implementation matches `plans/bl-b123-seats/plan.md`'s six stages, including both main-loop
  amendments (U4's Stage 3 rework; the Stage-2 widening to the three additional hardcoded
  `COCKPIT_MASKS[STATION_CO_PILOT]` reads `contacts.py`/`attack_run.py`/`crew_console.py`) —
  confirmed by Reviewer's point-by-point read and independently spot-checked here against the
  diff's Affected Files.
- No unplanned scope added silently: the one deviation (threading three extra hardcoded reads
  beyond the plan's own Affected Files list) is logged in `implementation.md`'s "Deviation from
  the plan, with reason" as a main-loop-directed decision, not a silent addition.
- No CLAUDE.md invariant violated: no raw flight-axis value on the wire (unaffected — this branch
  touches no flight-control write path), no omniscience violation (`station`/`seat`/`role` are all
  plain internal parameters, never a ground-truth field crossing into belief), default optic
  remains `UNAIDED_OPTIC` (unchanged — the pilot-seat cap only ever narrows the ceiling, never
  widens the default), mechanism/calibration separated into distinct commits (Stage 2a/2b vs. the
  mechanism commit), "sane values, always" — no new flight-axis or sight-aim value computation is
  introduced here; the optic/role/station values are all drawn from a closed, pre-validated set
  (`"pilot"`/`"copilot"`, `STATION_PILOT`/`STATION_CO_PILOT`), confirmed by Security.
- All new/modified files staged: `git status --porcelain` is empty at the merged tip (confirmed
  before and after this DoD pass's own file-list check).

## Testing

- Core logic covered: seat derivation, per-station mask selection, the sight-not-ready cap, all
  five command gates, the effector-role lookup, and the attack-run pause/resume are each covered
  by a dedicated test (listed in `implementation.md`'s "Tests Added"), and Reviewer confirmed these
  are mutation-sensitive (assert on side effects, not just return strings) for every gated handler.
- No existing tests broken: full suite above is clean; every new parameter defaults to today's
  value and that default-case equivalence was independently checked by Plan Aligner, Reviewer, and
  this pass by reading the gate conditions directly.

## Documentation

- **Reviewer findings addressed**: Required Fix 1 (implementation.md's test-count mislabeling)
  fixed in `dff66252`, confirmed above — the corrected log now states both the fast-set and
  full-suite numbers with the full-suite figure matching this pass's own independent run exactly.
  The one Optional Refinement (E9/ASP-17V traceability) is carried forward in this report's ledger
  below and in the roadmap entry, not silently dropped.
- **Accepted-items ledger** (`.claude/scripts/accepted-items-ledger.sh plans/bl-b123-seats`):
  `U1`, `U2`, `U3`, `U4` all found, each mentioned in `implementation.md` and traced to a specific
  stage. Built-or-deferred status for each:
  - **U1** (observ_off gated like observ_on, copilot-seat switch) — **built**, Stage 4
    (`test_observ_off_refused_from_the_pilot_seat`).
  - **U2** (bare "Unable.", no reason clause) — **built**, Stage 4
    (`_UNABLE_TEMPLATES["PILOT_SEAT"]`, exercised by every gated-handler test's exact-wording
    assertion).
  - **U3** (attack run pauses, not cancels) — **built**, Stage 6
    (`test_drain_attack_run_pauses_while_pilot_seat_and_flying`,
    `..._resumes_once_hands_are_free_again`).
  - **U4** (binoculars kept in the pilot seat when not flying) — **built**, Stage 3 (amended;
    `test_run_once_pilot_seat_caps_sight_to_binoculars_not_flying`,
    `..._flying_still_caps_to_naked_eye`).
  - No `U<n>` found unmentioned by the ledger script.
- **Non-obvious behaviour explained**: the fresh-vs-pre-poll seat read (Stage 5) is documented in
  code comments, `implementation.md`'s Notable Discovery 2, and now also in
  `notes/petrobrain-runtime-and-perception.md` (harvested below) as a generalizable pattern.
- **Deferred item with a named home**: E9 (ASP-17V read access for Petrovich-as-pilot) is not
  built in this batch. Checked against the "execute the unblock condition" rule — this deferral
  names no command, script, or query that would clear it (the user's own words were "not that's
  there much use for it"; the clearing condition is "a future pilot-seat Lua rule needs it," which
  is a design decision, not a runnable check), so there is nothing to execute here. It is tracked
  on `body-layer/ROADMAP/BL-B123.md`'s own "Settled 2026-11-17" checklist item (still unchecked),
  which Plan Aligner and Reviewer both named as its adequate home.

## Security

`plans/bl-b123-seats/security.md` — APPROVED, no Required Fixes. Dependency status: none. Deep
analysis covers the seat/station/role threading as internal parameter passing, not a new trust
boundary (the one externally-sourced datum, `apw_seat`, was already validated and already
security-reviewed on a prior branch).

## Performance

`plans/bl-b123-seats/performance.md` — APPROVED. Every new per-poll/per-candidate cost identified
is either a cheap dict-lookup swap (no new cost class) or gated to only fire when the matching
voice command/attack-run/report path is actually active.

---

## Acceptance boundary — what this feature's fixtures structurally cannot reach

Every test above runs against a fake `CrewConsole`/`ParkedFlightState` — a synthetic
`player_seat` string set directly in test setup. **No fixture in this suite can prove that DCS's
own camera-based `apw_seat` signal actually tracks a real seat swap reliably**: whether it updates
every poll with no lag, whether a rapid back-and-forth swap produces a stuck or stale reading, or
whether `Export.lua`'s own camera-position heuristic ever disagrees with where the player actually
is. The whole feature's gates are only as good as that one upstream signal, and nothing here
exercises it against the real DCS camera system. Separately, the placeholder rear-seat cockpit
mask is a known, explicitly-flagged approximation (a copy of the measured co-pilot numbers) — no
fixture can tell whether it produces an obviously-wrong detection pattern from the front seat,
because the fixture masks used in testing are deliberately synthetic, never the shipped numbers.
Both gaps are exactly what the test card below asks the user to check.

## Acceptance Testing Plan: Pilot/Copilot Seats (BL-B123)

**Goal:** Verify the real `apw_seat`/`player_seat` seat signal drives the optic/command/attack-run
gates correctly across a live seat swap, and spot any obviously-wrong rear-seat detection pattern
from the placeholder mask.

**This acceptance is live** (a DCS sortie) and **cannot be performed here**. Per the batch-testing
direction (2026-10-26), it does not gate the merge.

- **Published card:** https://claude.ai/artifact/X3gmeoFceVZmshj6rPCXX9
- **Source of truth:** `docs/acceptance/2026-12-12-bl-b123-seats-card.md`
- **Branch to fly:** `main` (merges there automatically on this PASSED verdict)
- **Tag:** `#needs-flight` on `body-layer/ROADMAP/BL-B123.md`

**Prerequisites**
- [ ] Type-checked and importable: `cd body-layer && .venv/bin/mypy src` — confirmed above, pass.
- [ ] body-layer restarted after pulling `main` (new keyword parameters, one new refusal template).

**Test Cases** (full detail in the card)
1. Rear seat (default) — 9K113/commands unchanged.
2. Swap to front seat — 9K113 lost, binoculars kept (not flying), naked eye only (flying).
3. Front seat, "observ on" — "Unable." bare.
4. Front seat, "point"/"launch"/"engage ... missiles" — "Unable.", no side effects.
5. Attack run active, swap to front seat — target/run kept, callouts continue (controls still
   player's).
6. Attack run active, front seat, Petrovich takes controls — callouts pause, resume on hand-back.
7. Swap back to rear seat — everything restored immediately.
8. Front-seat naked-eye scan — sanity-check against the placeholder mask.

**Edge Cases to Probe**
- Rapid back-and-forth seat swaps — no stuck/stale state.
- Seat swap with nothing else in flight — quiet, correct no-op beyond the one-time effector
  trigger.
- "observ off" from the front seat — gated the same as "observ on" (U1).

**Pass Criteria**
All eight test cases produce the expected gate/refusal/pause-resume behaviour, the real seat signal
shows no lag or stuck reading across repeated swaps, and the placeholder rear-seat mask does not
produce an obviously-implausible detection pattern. Acceptance status: **PENDING (live)**.

---

## Verdict

**DoD: PASSED**, scoped to tip `fa8c80c4faa5e6a42ef4b144113a88f5bc0c7157`.
**Acceptance testing: PENDING (live)** — card published, `#needs-flight` tagged; does not block
merge.
