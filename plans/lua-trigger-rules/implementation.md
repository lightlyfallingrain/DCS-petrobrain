### Implementation Summary

2026-12-15, main loop performing the Implementer role (`/non-agentic-workflow`). All four stages of
`plan.md` (as amended with U13 and the Stage 3 matrix), body-layer only. Commits: Stage 1
`c9d5c88e`, Stage 2 `21e703a2`, Stage 3 `3628513e`, Stage 4 `aa584b73`.

### Decisions built (plan.md U1–U13, D-A, D-B)
U1 shared `_run_rows`, `make_effector_table` → `SwitchRow`/`WaitRow` (Stage 1) · U2 no overlap
check, README says so (Stage 3) · U3 `make_effector_table` rejects a condition; `effector.get` not
built, as decided · U4 `table_queue`, serial (Stage 1) · U5 loops in `switches.lua` (Stage 4) ·
U6 `when.trigger` roles (Stage 2) · U7 handler called with no arguments (Stage 2) · U8
`param.flying`/`flight_mode` (Stage 2) · U9 `param.player_seat` reads `pilot` before a reading
(Stage 2) · U10 nothing built, as decided · U11 bindings keyed by trigger name (Stage 2) · U12
`effector.sequence` (Stage 2) · U13 `seat-pilot` stops only when the player flies (Stage 4) · D-A
`effector.` namespace (Stage 2) · D-B three tables migrated, `.md` files deleted (Stage 4).

### Files Changed
- `body-layer/src/belief/effector_sequences.py` — `EffectorTable` and `make_effector_table` (same
  registry and 64-arg checks a `.md` file fails to load on; rejects a `condition`, U3).
- `body-layer/src/belief/effector_engine.py` — `_run_rows` extracted from `advance`'s per-trigger
  loop (body moved verbatim; pending re-fire stays in the caller); `EffectorRunState.table_queue`
  + `fired`; `enqueue_table`, `drain_fired`; `fire_trigger` = `_start_trigger_run` + `fired`
  append. Queue head runs after trigger runs, before ad hoc writes; a finished head lets the next
  start the same poll.
- `body-layer/src/rules/loader.py` — `RawTriggerBinding`, collected through the same per-file sink,
  so a file that fails to load drops its bindings.
- `body-layer/src/rules/actions.py` — `TableRowSpec`, `TABLE_WAIT_MAX_S`/`TABLE_STEP_DELAY_MAX_S`,
  `ActionContext.validate_effector_row`/`request_effector_table`, `PARAMS`
  (`flying`/`flight_mode`/`player_seat`).
- `body-layer/src/rules/engine.py` — `when.trigger`, `CompiledTriggerHandler`, `TriggerOutcome`,
  `RuleSet.trigger_handlers`, `_SEQUENCE_PRELUDE` (trusted Lua: `sequence`/`execute`, weak-keyed
  ownership so `execute` only takes a `sequence()` table, `error(..., 2)` for the rule file's
  line), per-file `effector` table, `param` table, `run_trigger_handlers`.
- `body-layer/src/belief/crew_console.py` — `pending_effector_writes` now carries
  `EffectorTable` too (one queue, request order); `queue_effector_table` (buffer-then-commit, as
  `queue_effector_write`); `trigger_rule_runner` field.
- `body-layer/src/body.py` — closures `_validate_effector_row`, `_request_effector_table`,
  `_run_trigger_rules`; in the poll loop, before the pending drain: drain `fired`, run handlers
  with a fresh seat read, speak lines, set `action_file_error_pending` on error; the drain
  enqueues tables. Two dated comments repointed at `switches.lua`.
- `body-layer/tools/check_rules.py` — check 5: trigger handlers dry-run over player seat (2) ×
  who flies (player / m1 / m2) × Petrovich role (2), real registry.
- `body-layer/tools/render_triggers.py` + regenerated `config/sequences/triggers.md` — note that
  rules bind the same names.
- `body-layer/config/rules/README.md` — "Trigger rules and effector tables", `param.*` table,
  failure bullet.
- `body-layer/config/rules/switches.lua` — new; the three migrated tables.
- Deleted `config/sequences/mi-24p/{controls-to-petrovich,controls-to-player,seat-pilot}.md`.
- `body-layer/config/sequences/mi-24p/effectors.toml` — one comment repointed.

### Tests Added
- `tests/test_effector_engine_tables.py` (14) — per-step writes + `says`; step 0 back to back; wait
  row holds a momentary press; self-check skip still speaks; two tables strictly serial; table and
  `.md` run both progress; empty table not queued; reset drops queue; `fired` records every call
  incl. pending no-op, drains; `make_effector_table` rejections; `read_args`.
- `tests/test_rules_trigger_handlers.py` (29) — bad bindings (4 shapes) disable one binding;
  failed file drops bindings; load order; role filter; failing handler does not stop the next and
  its executed table stays; `unable`; build+execute incl. loop/wait/says/step; several executes in
  call order; empty table no-op (counterfactual run: red without the guard, restored by
  checksum); row errors at the rule file's line (7 shapes); bad step; refused table; execute from
  a speech rule; params across fd_mode × seat; param with argument; speech-rule table commits
  only on success (counterfactual run: red when committing regardless, restored by checksum).
- `tests/test_check_rules_tool.py::test_trigger_rule_mistakes_are_reported` — bad binding, bad row
  with line, a mode-2-only failure (plan check finding 1).
- `tests/test_shipped_switch_rules.py` (8) — the shipped `switches.lua` content.

### Existing tests changed (flag for Reviewer)
- `test_effector_engine.py::test_fire_trigger_second_pending_fire_is_a_noop` — asserted full-state
  equality; `fired` now records that firing by design (E1). Narrowed to "equal except `fired`",
  plus an assertion that `fired` grew by one.
- `test_body.py` — `test_shipped_controls_to_petrovich_sequence_turns_every_sau_channel_off` and
  `test_shipped_controls_to_player_sequence_turns_the_sau_channels` removed with the files they
  read (D-B); the same assertions, row for row, now run against `switches.lua` in
  `test_shipped_switch_rules.py`.

### Checks
body-layer: `ruff format --check` pass · `ruff check` pass · `mypy src` pass (106 files) ·
`fast-tests.sh body-layer` 3358 passed, 4 xfailed, 1 failed:
`test_mission_reading_client.py::test_request_full_polls_until_done_and_deposits_each_state` —
module untouched by this branch, passes 3/3 run alone: a timing flake under load.
`tools/check_rules.py` on the shipped rules: ok, 6 files.

### Notable Discoveries
- The worktree has no `.venv`, so the pre-commit rule check skips (`rule check skipped`); run it by
  hand with the main checkout's interpreter.
- Upper bounds on `t.wait` (60 s) and `step_delay_s` (10 s) are new: the `.md` format bounds both
  only below. A first cut so one table cannot hold the serial queue for minutes (largest shipped:
  0.5 s wait, 1.0 s step). Not tunables — input validation.
- `_SinkHolder` is shared by speech and trigger handlers, as it already was between the voice and
  REPL threads; lupa's runtime lock serialises the Lua calls, but `sink.lines` swapping is not
  locked. Pre-existing shape, not widened in kind.
- Comments pruned: none; two dated comments in `body.py` and one in `effectors.toml` repointed.

### Review fixes (review.md, round 1)
- R1 `tests/test_body_trigger_rules.py` — seat change in the real poll loop → bound rule → table
  → write, with `seat-pilot` bound `copilot` so a stale role read fails it. Mutations run, each red:
  enqueue branch dropped, dispatch disabled, role hard-coded `pilot`; restored by checksum.
- R2 `tools/check_rules.py` — the trigger dry run checks `effector.write` against the registry and
  reports it; `test_trigger_rule_mistakes_are_reported` extended.
- R3 this file's "Decisions built" section.
- Optional taken: `t.wait(1/0)` case.
