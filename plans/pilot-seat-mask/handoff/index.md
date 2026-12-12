# pilot-seat-mask — OpenCode hand-off index

Plan: `plans/pilot-seat-mask/plan.md`. Packets written at `a7dac80e`. Branch `feature/pilot-seat-mask`.

| packet | tier | title | depends on | status | base sha | result sha | outcome |
|---|---|---|---|---|---|---|---|
| 1-P1 | C | Optional top edge on the cockpit occlusion mask | — | [ ] | (handoff commit) | | |
| 2-P1 | C | Measured rear (pilot) seat window | 1-P1 | [ ] | | | |

Both stages are below the skill's ~60-line "not worth a packet" mark (1-P1 roughly 60–90 lines with
tests, 2-P1 ~30). Handed over anyway as a trial, at the user's request (2026-12-12).
