# WB-2..WB-5 DoD

Role: DoD self-review (non-agentic workflow; not independent). User asked for DoD and merge when ok
(2026-12-24). Revision: `556a05eb` on `feature/wb-2-lifecycle` (code as of `63f7211e`), based on
`experiment/codex` `90a38083` (up to date). **Verdict: PASSED (self-review).**

## Checks run on `556a05eb`

| Check | Result |
|---|---|
| aircraft-layer `subproject-checks --verify` / `fast-tests --full` | passed (801 fast) / 2276 passed, 12 xfailed |
| body-layer `subproject-checks --verify` / `fast-tests --full` | passed (4105 fast) / 5019 passed, 4 xfailed |
| audio-adapter `subproject-checks --verify` / `fast-tests --full` | passed (914 fast) / 1055 passed, 2 skipped |
| `luac5.1 -p` mission-start hook | OK |
| `tools/check_rules.py` | ok, 12 rule files |
| `generate_defaults.py --write` | no diff (generated defaults current) |
| Worktree | clean |

## Coverage

- Decisions U1-U4 (WB-2), U1-U4 (WB-3), U1-U5 + voice (WB-4), WB-5 design: each mapped to tests in
  the plan's `review.md`; branch findings F1-F3 fixed with tests, F4 accepted by the user.
  `accepted-items-ledger.sh` does not parse the `**Ux …** **Answered:**` form; coverage checked by hand.
- Integration read: `body.py` builds one `WingbrainManager` (belief = Petrovich's store), polls it
  after `run_once` under its own exception guard, runs wingman triggers after, routes `channel=radio`
  transcripts to wingman rules only, shuts down wingbrains and wingman speech on exit. Collector
  wires `WingmanSender` (loopback 7807). Hook splices only range-checked integers; true→grid heading
  wrapped `% 360` before the hook's 0-359 clamp.
- Open nits (non-blocking): `wingman-separated` also checks during `rejoin`; a goal chunk answering
  `ERR|…` is recorded as applied.

## Not verified

No live flight (none agreed). Command map not updated (user, 2026-12-24).
