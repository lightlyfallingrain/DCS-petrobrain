# WB-3 review

**Role:** self-review (non-agentic workflow; not an independent review or DoD).
**Revision:** 58eb5cf4 (code); roadmap text in the same commit as this file.
**Verdict:** PASS.

## Checks

| Check | Result |
|---|---|
| aircraft-layer `subproject-checks --verify` | passed (799 fast) |
| aircraft-layer full suite | 2274 passed, 12 xfailed |
| body-layer `subproject-checks --verify` | passed (4018 fast) |
| body-layer full suite | 4977 passed, 4 xfailed |
| `luac5.1 -p` mission-start hook | OK |
| `generate_defaults.py --write` | adds `ARRIVAL_RADIUS_M` only |

## Decisions → evidence

| Decision | Evidence |
|---|---|
| U1 mode lasts until new command or rejoin | goals held and resent (`test_goal_resent_each_tick_rejoin_three_times`); hook applies once (`test_repeated_goal_is_applied_once`) |
| U2 fly-to → hold or rejoin | `TestArrival` (hold at point, rejoin, short of point) |
| U3 rule actions + debug write | `TestRuleActions`, `TestDebugApi`; README "Wingman actions" |
| U4 altitude with reference | parse rejects one without the other; `RADIO`/`BARO` in hook tests |
| Design: numbers only spliced, sequence check, clamps, release | `test_wingman_hook.py` (28), `test_wingman_command.py` (22) |

## Findings

- **Fixed during review:** goal-chunk prelude returned `ERR|…` inside `pcall` (would log `OK|ERR|…`); now raises. Two test set-ups corrected.
- **Accepted, noted in plan risks:** `RADIO` altitude and aircraft `Orbit` not flown in WB-1; a fast aircraft may cross the 300 m arrival radius between ticks.
- **Minor:** a fly goal sent before the wingman's first state has no true→grid correction (a few degrees); later sends repeat the first `goal_id`, so the hook keeps it. Not fixed.
- **Wording (player-facing, new):** "Unable, no wingman." / "Unable, no such wingman."

## Performance

One `POST /command/wingman` per wingbrain per tick on the poll thread while a goal is held, `rejoin` three times; same posture as WB-2's per-poll GETs. Hook: one bridged call a second while any wingman steers; at most 20 datagrams a frame.

## Security

Hook listener loopback-only, open only while a mission runs. Collector rejects unknown fields and non-integers; the hook checks types again and splices only integers into fixed chunks. Only AI members are addressable (humans never stored). Body-layer debug API stays loopback and opt-in (`--debug-api`). No new dependencies.

## Not verified

No live flight. Deploy: copy the mission-start hook to `Saved Games\DCS\Scripts\Hooks\`, restart DCS, restart collector and body-layer.
