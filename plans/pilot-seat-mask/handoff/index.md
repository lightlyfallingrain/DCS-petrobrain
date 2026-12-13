# pilot-seat-mask — OpenCode hand-off index

Plan: `plans/pilot-seat-mask/plan.md`. Packets written at `a7dac80e`. Branch `feature/pilot-seat-mask`.

| packet | tier | title | depends on | status | base sha | result sha | outcome |
|---|---|---|---|---|---|---|---|
| 1-P1 | C | Optional top edge on the cockpit occlusion mask | — | [x] | f3ed00f8 | 90cda2d4 | clean — scope, checks, done-when, every step present; first pass |
| 2-P1 | C | Measured rear (pilot) seat window | 1-P1 | [x] | 90cda2d4 | 55ed31c7 | clean — numbers exact; also reworded a historical "clearly-placeholder" (front-seat history) to satisfy the done-when grep, which the packet's grep over-reached into |

Both stages are below the skill's ~60-line "not worth a packet" mark (1-P1 roughly 60–90 lines with
tests, 2-P1 ~30). Handed over anyway as a trial, at the user's request (2026-12-12).

OpenCode's own `/review` approved both (user, 2026-12-13). Claude intake 2026-12-13: both clean, no fix rounds.
