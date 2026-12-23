# Review (self-review)

- Role: Reviewer, self-review (non-agentic workflow; not an independent review)
- Assessed revision: `d61d8e46` on `experiment/codex` `6c705d0d`
- Verdict: **FAIL**: fix F1 and F3/F4; F2 needs a user decision

## Findings

| ID | Severity | Finding | Fix |
|---|---|---|---|
| F1 | plausible correctness | `launch_authorized_edge` rejects samples more than 0.5 s from `runner.last_t_sim` in either direction. `last_t_sim` is the telemetry time `run_once()` read at the start of the poll. The servo sample is fetched after `run_once()` and the readback block. If that work takes over ~0.3 s, a fresh sample looks "future", so the trigger silently misses that poll, and every poll while work stays slow. | Allow newer samples up to one poll interval plus margin (about 2 s forward). Keep the 0.5 s limit backward. Mission restart still rejected (old cache t ≫ new t_sim). Add a test. |
| F2 | behavioural (user) | The body polls at 1 s. A lit interval lasting 1–2 s fires only if a poll lands inside it after the hold: a 1.2 s interval is missed about 80 % of the time. Lag from 1 s lit to the trigger is 0–1.2 s. | Accept it, or have the Lua side also report the last finished interval (start and length) so a hold reached between polls still fires. |
| F3 | nit | `sight.lua`: the new lamp block sits between `sight_servo_tick`'s doc comment and the function. That comment now reads as if it described `ARG_LAUNCH_PERMISSION`. | Move the block above that comment. |
| F4 | nit | mypy: `tests/test_sight_effector.py:164,179` add new `arg-type` errors (list invariance). | `_fires` takes `Sequence[...]`. |

## Checked, no finding

- Lua tick and push use the same `t` in `LuaExportAfterNextFrame`; both are gated on `has_9k113`. The lamp is timed in hands-off mode. `on_stop` resets the timer.
- Wire compatibility: an older Export.lua sends no field, so the value is `None` and nothing fires. Export version bumped in both places.
- Body side: gated on `EQUIPMENT_9K113`. `AircraftLayerError` is caught. `guidance_unit_state` resets on mission restart. The tuning constant is in generated `defaults.toml`. `triggers.md` matches `TRIGGER_INFO`.
- Scope matches the plan (trigger only). No roadmap entry exists for this work (small, plan-only).

## Checks run on `d61d8e46`

- `luac5.1 -p` Export.lua + Petrobrain/*.lua: OK
- aircraft-layer pytest: 2191 passed, 12 xfailed. ruff clean. mypy: no errors in touched files.
- body-layer pytest: 4925 passed, 4 xfailed. ruff check and format clean. mypy: only F4 is new in touched files (441 errors baseline-wide).
