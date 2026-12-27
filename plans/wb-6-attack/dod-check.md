# WB-6 DoD

Role: DoD self-review (non-agentic workflow; not independent). User approved merge without independent
review (2026-12-25). Revision: code as of `8ef34752` on `feature/wb-6-attack`, based on `experiment/codex`
`aef514f3` (up to date). **Verdict: PASSED (self-review).**

## Checks

| Check | Result |
|---|---|
| aircraft-layer `subproject-checks --verify` / `fast-tests --full` | passed / 2312 passed, 12 xfailed (`6c3ddc79`; unchanged since) |
| body-layer `subproject-checks --verify` / `fast-tests --full` | passed / 5043 passed, 4 xfailed (`8ef34752`) |
| `luac5.1 -p` mission-start hook; bridged chunks run in Lua tests | OK |
| `tools/check_rules.py` | ok, 12 rule files |
| `generate_defaults.py --write` | no diff (no new tuning) |
| Worktree | clean |

## Coverage

- U1–U6 and design mapped to code and tests in `review.md`; ledger script does not parse the
  `**Answered (date):**` form, checked by hand.
- Integration read: debug API → `WingbrainManager.submit` → `Wingbrain` goal → `post_wingman_goal` →
  collector `parse_wingman_command` → `WingmanSender` → hook `buildGoal` → `AttackUnit`; release watchdog
  and shutdown rejoin cover attack goals. No spoken vocabulary or rule files changed.
- Accepted limit: a refused or DCS-dropped order is logged only; the goal holds until the target burns,
  dies or disappears, or a new goal (U2, U4).
