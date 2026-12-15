# lua-trigger-rules — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/lua-trigger-rules`)

Branch: `feature/lua-trigger-rules` · worktree `/Users/sg/Code/DCS-petrobrain-lua-triggers` · tip: see `git log -1` (this file's commit) · base `main` at `b0305ac7` (main now `af5eacae`, +2 housekeeping commits: `/non-agentic-workflow` skill — no body-layer change, no rebase needed)

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done | explore-notes.md, alignment.md (Goal check + Plan check 2026-12-15), plan.md (U13 + Stage 3 matrix amended) |
| 2 Implement + review | done — all 4 stages, review APPROVED round 2 | implementation.md, review.md |
| 3 Perf + security | done — perf APPROVED — MONITOR, security APPROVED, no change requests (self-review) | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

Earlier work on this branch (explore, goal check, plan) was done in normal mode before this skill
existed; non-agentic mode starts at the Plan check.

## Next action
Segment 4: DoD (`.claude/agents/dod.md`) → `dod-check.md`: `fast-tests.sh body-layer --full`,
checklist, notes harvest, roadmap entry + "does this change the next milestone" line, test card for
the Stage 4 `#needs-flight` switch sets; delete this file in the DoD commit; PASSED → `/merge`.

## User decisions this session
- Q-P1 (2026-12-15): *"stops: in mode 2, do nothing. Let DCS handle it the way it has been coded to do."* → U13.
- Segment 2 scope: *"all four"*.

## Open questions for the user
(none)

## Things a resuming session would otherwise get wrong
- `controls-to-petrovich` fires only on entering **m1**, never m2 (`effector_sequences.py` `CONTROLS_TO_PETROVICH`). `controls-to-player` fires from m1/m2/taking → off.
- Sequence files live in `body-layer/config/sequences/mi-24p/`, not `config/sequences/` directly.
- explore-notes round 3 says `effectors.create_table`; superseded by U12 `effector.sequence()` and D-A `effector.` namespace.
- No shipped `.md` table uses the `condition` column (checked in round 3).
- Worktree has no `.venv`: use `/Users/sg/Code/DCS-petrobrain/body-layer/.venv/bin/<tool>`; the pre-commit rule check skips, run `tools/check_rules.py` by hand.
- `test_mission_reading_client.py` flakes under xdist load (2 s `_wait_for`), a different test each run; untouched by this branch.
- `#needs-flight` for Stage 4: user verifies the switch sets in DCS (controls handover both seats, seat swap while Petrovich flies m1/m2).
