# BL-B169 — Definition of Done

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; the 9K113 is a simulated sight.

DoD role performed by the main loop under `/non-agentic-workflow`, 2026-12-17. **Verdict scoped to
tested tree `e01ed3ae`** (code); later commits on the branch are docs only (this report, roadmap,
notes, card source).

**DoD: PASSED** · Acceptance: **PENDING (live)** — card https://claude.ai/artifact/UkK259PWUM6PEQ1wtefLwA,
source `docs/acceptance/2026-12-17-bl-b169-card.md`, `#needs-flight` on `[[BL-B169]]`.

## Checklist

| criterion | result |
|---|---|
| Subprojects touched (from the diff vs merge base) | body-layer only (plus `plans/`, `docs/`, `notes/`, `.claude/agent-memory/`, root `ROADMAP.md`). `mission-interpreter/` appears in `main..HEAD` only because `main` advanced; not touched by this branch |
| Full suite `fast-tests.sh --full body-layer` @ `e01ed3ae` | **4552 passed, 4 xfailed** (2:33) |
| ruff format / ruff check / mypy --strict | pass (110 files) |
| `check_rules.py` | ok, 6 rule files |
| Debug output / TODOs | none added |
| Matches plan | Amendments 1–3 built; superseded D1/D2/D7/D9 not built, as planned; two judgement calls recorded in `implementation.md` |
| Reviewer fixes | R1 addressed (pass 2 APPROVED). **Self-review** — no independent read |
| Performance | APPROVED (`performance.md`) |
| Security | APPROVED (`security-review.md`) |
| New files staged | yes |

## Accepted decisions (ledger)

- **U1** — built: Stage 2 (`d64e5aa4`), `tests/test_deferred_look_waits_for_alignment.py`.
- **U2** — built as Amendments 2–3: Stage 1 (`58846144`), `tests/test_sight_serves_the_scan.py`
  (box legs, out-of-gimbal, compass span) + runner spy tests (`09290a29`).
- **U3** — built: Stage 1, `decide(sight_usable=…)`, `TestEyesUntilTheSightCanServe` + runner spy
  tests.

## Acceptance boundary — what the fixtures cannot reach

- Whether DCS's 898 lamp actually reaches `guidance_unit_state.align_observed` at the moment the
  head becomes usable in flight, and how long it takes (measured 10–13 s in October probes).
- Whether the 9K113 visibly slews onto the mark — the fixtures check steps and the optic choice,
  not the servo or HUD picture.
- How the silent wait in the "look" path feels to the pilot.

## Notes harvest

One bullet to `notes/the-9k113-sight-bl-b64.md`: "usable" is not "OBSERV on" (960/home phase vs
898). Recurring-fix check: R1 (untested wiring of a new parameter) — first recorded instance,
saved as a reviewer memory; not yet a pattern.

## Unblock condition executed

`#needs-flight` clears on a flight of the card from `main`; the card's commands are existing voice
commands, readbacks checked by `tests/test_rule_scan_mark.py`; the live start is UNVERIFIED.

## Does this change the next milestone?

No reordering. "OBSERV on" no longer means the 9K113 is in use — `sight_usable` does; `[[BL-18]]`
and later ATGM work should key on that. `[[BL-B170]]` is the known path that still does not.
