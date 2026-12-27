# WB-2..WB-5 branch self-review

Role: self-review of the whole branch (non-agentic workflow; not independent, not DoD).
Revision: `63f7211e` on `feature/wb-2-lifecycle`, based on `experiment/codex` `90a38083` (up to date).
**Verdict: PASS (self-review).** First pass at `103ee55f` was CHANGES REQUIRED (`09bb4d8c`).
Stage verdicts in each plan's `review.md` stand. Merge needs the user's word.

## Checks on `63f7211e`

| Check | Result |
|---|---|
| aircraft-layer `subproject-checks` / full suite | passed (801 fast) / 2276 passed, 12 xfailed |
| body-layer `subproject-checks` / full suite | passed (4105 fast) / 5019 passed, 4 xfailed |
| audio-adapter `--verify` | passed, 914 fast (untouched since `f4749621`, full suite there: 1055 passed) |
| `luac5.1 -p` mission-start hook | OK |
| `generate_defaults.py --write` | adds `DAMAGED_COOLDOWN_S` only |

## Findings

| ID | Finding | Outcome |
|---|---|---|
| F1 | Hook released a goal after 10 s of model time and ignored its resend: time acceleration or a body-layer stall left the wingman in formation while body-layer held the goal | **Fixed:** release on real time; released goal forgotten so a resend reapplies it. Tests: `test_resent_goal_is_kept_under_time_acceleration`, `test_goal_resent_after_release_is_applied_again` |
| F2 | Wingbrains ticked before `run_once`, against the WB-5 claim "store first" | **Fixed:** wingbrain poll and trigger dispatch moved after `run_once` |
| F3 | "I'm hit." on every `life` drop | **Fixed (user 2026-12-24):** `DAMAGED_COOLDOWN_S` 30 s; `test_damaged_again_only_after_the_cooldown` |
| F4 | `wingman-lost` is DCS truth spoken by Petrovich, beyond his perception | **Accepted (user 2026-12-24):** for now; replaced later |
| Nit | `wingman-separated` also checks during `rejoin` | Open; no shipped rule binds it |
| Nit | A goal chunk answering `ERR|…` is recorded as applied | Open |

## Not verified

No live flight (none agreed). Deploy: hook copied + DCS restart; restart collector, audio-adapter,
capture and body-layer; `en_US-ryan-medium` downloaded.
