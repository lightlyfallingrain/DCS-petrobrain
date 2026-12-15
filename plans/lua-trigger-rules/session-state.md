# lua-trigger-rules — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume feature/lua-trigger-rules`)

Branch: `feature/lua-trigger-rules` · worktree `/Users/sg/Code/DCS-petrobrain-lua-triggers` · tip: see `git log -1` (this file's commit) · base `main` at `b0305ac7` (main now `af5eacae`, +2 housekeeping commits: `/non-agentic-workflow` skill — no body-layer change, no rebase needed)

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, pending Q-P1 answer + Stage 3 matrix amendment | explore-notes.md, alignment.md (Goal check + Plan check 2026-12-15), plan.md |
| 2 Implement + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

Earlier work on this branch (explore, goal check, plan) was done in normal mode before this skill
existed; non-agentic mode starts at the Plan check.

## Next action
Apply user's answer to Q-P1 to plan.md Stage 4 (`seat-pilot` condition), amend Stage 3 dry-run
matrix to 3 holder states (player / m1 / m2) × 2 seats × roles (Plan check finding 1). Then
Segment 2: Implementer, Stage 1 (`effector_sequences.py` `EffectorTable`, `effector_engine.py`
`_run_rows` extraction + table queue), per plan.md.

## User decisions this session
(none yet this session — all prior decisions are U1–U12 / D-A / D-B in plan.md)

## Open questions for the user
- Q-P1 (alignment.md, Plan check): mode 2 + return to pilot seat — stops on (as today) or off (as mode 1)? Recommended: on, condition `param.flight_mode() ~= 1`.
- Segment 2 scope: all four stages (default) or a subset.

## Things a resuming session would otherwise get wrong
- `controls-to-petrovich` fires only on entering **m1**, never m2 (`effector_sequences.py` `CONTROLS_TO_PETROVICH`). `controls-to-player` fires from m1/m2/taking → off.
- Sequence files live in `body-layer/config/sequences/mi-24p/`, not `config/sequences/` directly.
- explore-notes round 3 says `effectors.create_table`; superseded by U12 `effector.sequence()` and D-A `effector.` namespace.
- No shipped `.md` table uses the `condition` column (checked in round 3).
