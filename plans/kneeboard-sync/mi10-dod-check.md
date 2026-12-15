# MI-10 — Definition of Done

DCS World video game add-on (Mi-24P), single-player; nothing here touches real hardware.

**Verdict: PASSED.** Scoped to tree at `ca41f756` plus this commit's docs/roadmap/notes changes
(no code after `ca41f756`). Branch `feature/mi10-kneeboard-sync`, base `main` `4a2b541d`.
Performed by the main loop in the DoD role (non-agentic session).

**Scope:** `plans/kneeboard-sync/plan.md` Stage 5 (MI side), as amended (U1, U3, A1-A8, security
choice C). Stage 6 (two-device acceptance) is the user's: `#needs-flight`, card below.

## Code quality

Touched subprojects (from `git diff --name-only main..HEAD`): `mission-interpreter` only (plus
`.claude/agent-memory`, `docs/`, `notes/`, `plans/`, roadmap files).

| Check | Result |
|---|---|
| `ruff format --check src tests` | 88 files already formatted |
| `ruff check src tests` | All checks passed |
| `mypy src` (strict, from the subproject) | no issues in 54 source files |
| `fast-tests.sh --full mission-interpreter` at `ca41f756` | 527 passed, 5 skipped |
| `node --test mission-interpreter/tests/js/*.test.mjs` | 22 passed, 0 failed |
| `node --check` on `edit-sync.js` and the page's inline script | pass |
| `/dod-check` script | debug output 0, TODO 0, error suppression 0, agent-memory paths PASS; "untracked" was this card file, staged in this commit |

File size: `service/server.py` 735 → 974 lines (already over the script's 400-line split line
before this feature), `service/store.py` 297 → 405. The script's size list did not reach
mission-interpreter's files; not split here — a split of the MI server by route family would be its
own refactor. Noted, not blocking.

## Scope and correctness

- Matches Stage 5 as amended; no RC change, no Petrovich behaviour. One addition beyond the plan
  text, decided with the user: write gating (security, "C").
- Accepted decisions, read by hand (the ledger script does not parse this plan's "settled"
  wording — reviewer memory `project_ledger_misses_settled_decisions.md`):
  - **U1** per mission, not per run — built: `store.py` per-key files, no `run_id` on any route;
    tests `test_edits_are_per_mission_key`, `test_edits_survive_a_new_store_instance`.
  - **U2** malformed `?mission=` → standalone — RC's side (RC-5); MI only ever sends a well-formed
    key: `chartMissionKey`, test "chart mission key".
  - **U3** (a) brief per section — built: `save_brief_section`, per-section routes; tests
    `test_a_brief_section_write_leaves_every_other_section_as_stored`,
    `test_two_devices_writing_different_sections_keep_both`.
  - **A1-A8** — each built, listed in `mi10-implementation.md`; A3's two rules each have a named JS
    test shown red without its guard.
- Invariants: none touched (no DCS data, no coordinates, no Petrovich action).

## Reviews

- Review (`mi10-review.md`): APPROVED WITH MINOR FIXES, both applied; re-review of the security
  fix APPROVED. **Self-review throughout**, stated in each report.
- Performance (`mi10-performance.md`): APPROVED — MONITOR, measured.
- Security (`mi10-security.md`): APPROVED; low-risk finding fixed (user "C"); `[[MI-B11]]` filed
  (pre-existing, no socket read timeout).

## Acceptance boundary — what no fixture here reaches

The page's wiring in a real browser: first paint with shared edits, per-section redraw on a poll,
the hold while a section or the nav plan is in Edit, Done-without-change restoring the plan, the
floating nav panel re-rendering on the Map tab, the iframe carrying `mission=`. The server, the
store and the sync rules are tested; the DOM is not (no harness in MI). Same class as the F10
`Scan` miss: code doing what it says against a surface no fixture observes.

**Acceptance: PENDING (live).** Card: `docs/acceptance/2026-12-15-mi10-kneeboard-sync-card.md`,
published https://claude.ai/artifact/Qm8tfpMD5u7maJikxsLysu — branch `main`. One session clears
both `[[MI-10]]` and `[[RC-5]]` Stage 6. Card commands: `./run-mission-interpreter.sh` verified to
start (`--help`, real output); end to end UNVERIFIED (needs world-model, DCS, a reading), labelled
so on the card. A two-client HTTP run against a throwaway service is pasted on the card.

## Knowledge harvest

`notes/wire-protocol-validation.md` +2 bullets: `parse_constant` misses `1e999`; whole-document
last-writer-wins plus hold-while-editing lets a stale device undo another's edit (write per item;
Done without change writes nothing). Memories: implementer (overflowing float), reviewer (ledger
misses "settled"), security (deep JSON nesting not a crash here), dod (recurring prose count — 8th
occurrence).

**Recurring-fix signal:** the review's only required fix was a hand-written count (13 vs 14) —
the 8th prose-count-of-a-code-set occurrence. It happened inside one mind with no hand-off, so the
remedy stays mechanical: `pytest --collect-only | grep -c` before writing a number.

## Roadmap

`mission-interpreter/ROADMAP/MI-10.md` `[x]` `#status/done #needs-flight` with the done-entry and
the next-milestone line (no change to the next milestone); index line; `RC-5.md` Stage 6 points at
this card; root `ROADMAP.md` Mission Interpreter and Raster Chart Viewer rows. Merge sha filled at
merge.

`session-state.md` deleted in this commit (transient; the reports are the record).
