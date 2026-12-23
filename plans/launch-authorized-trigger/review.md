# Review (self-review)

- Role: Reviewer, self-review (non-agentic workflow; not an independent review)
- Assessed revision: `1ec839f6` plus the pass-3 test fix, committed together with this file
- Verdict: **PASS (self-review)**. Independent review not done.

## Pass 1–2

Pass 1 findings F1–F4 resolved or made obsolete by the U2 rework (git history, `6e65f409`, `1ec839f6`).

## Pass 3 findings

| ID | Finding | Outcome |
|---|---|---|
| F5 | Plan's verification lists a body non-9K113 case; no test covered the `runner.equipped(EQUIPMENT_9K113)` gate. | Fixed: `test_a_pushed_launch_authorized_event_without_the_9k113_is_drained_unfired` (UH-1H: event drained, no state change, no write). Fails with the gate removed. |
| N1 | `PlaybackEventSender.__init__` default `timeout_s=1.0` repeats `json_event_sender._POST_TIMEOUT_S`. | Nit, not changed. |

## Checked, no finding

- Lua port matches `feature/codex-auto-launch` `sample_launch_permission`; send flag reset only on a new interval; failed send retried next frame; called only when `has_9k113`; `client` is the shared global, same send/close pattern as `push_sight_servo_state`.
- Collector: strict line validation, dropped quietly without `--body-events-url`; `JsonEventSender` is the former `PlaybackEventSender` body unchanged.
- Body: route-separated strict parsing, wake, drain on every aircraft, 9K113 gate, `lit_since` dedup, 5 s skew guard; `guidance_unit_state` resets per mission. `triggers.md` matches its generator.
- Security: one LAN route on the existing listener, same body cap, exact-key finite validation.
