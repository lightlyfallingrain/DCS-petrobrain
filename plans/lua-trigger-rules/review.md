### Review Summary

2026-12-15, main loop performing the Reviewer role under `/non-agentic-workflow` — **self-review**:
the same session wrote plan, code and this review. Mitigation used: read from the diff
(`git diff main...HEAD`) and `plan.md` as written, checklist walked item by item, mutations run
rather than reasoning about coverage. Branch `feature/lua-trigger-rules` at `aa584b73`
(+ `implementation.md`).

Scope matches the plan's four stages; nothing outside body-layer, no new dependency, no tuning
constant needed (the two new bounds are input validation, not behaviour — agreed). Engine
extraction is behaviour-neutral: 76 pre-existing engine/sequence tests pass, one narrowed for the
`fired` record (justified in `implementation.md`). Module placement follows the existing seam
(`rules/` gets closures from `body.py`, never imports the engine).

**Decision ledger, by hand** (the ledger script reads only a "Decisions Requiring User Input"
section; this plan keeps its decisions in a table):

| decision | where |
|---|---|
| U1 Lua tables, existing engine | `_run_rows` shared by `.md` runs and the queue; `make_effector_table` → same `SwitchRow`/`WaitRow` |
| U2 coexist, no clash handling | nothing checks overlap; README says so |
| U3 no condition column; `effector.get` later | `make_effector_table` rejects a condition; `effector.get` not built |
| U4 serial, in order | `table_queue`; `test_two_tables_run_one_after_the_other`, `test_several_executes_queue_in_call_order…` |
| U5 loops ok | `switches.lua` uses loops; `test_handler_builds_and_executes_a_table` |
| U6 role pilot/copilot/any | `when.trigger`; `test_role_filters_handlers` |
| U7 no payload | handler called with no args |
| U8 `flying()` m1/m2, `flight_mode()` | `PARAMS`; `test_params_read_…` |
| U9 no `unknown`, seat defaults pilot | `_param_player_seat`; param test `seat=None` |
| U10 reload at restart enough | nothing built, by decision |
| U11 custom triggers not blocked | bindings keyed by name (`TRIGGER_NAMES`) |
| U12 `effector.sequence()` | built |
| U13 mode-2 stops left to DCS | `switches.lua` `seat-pilot`; `test_seat_pilot_turns_the_stops_on_only_when_you_fly` (m1, m2) |
| D-A `effector.` namespace | built |
| D-B migrate three tables | Stage 4, `.md` files deleted, content tests moved row for row |

### Required Fixes
- **R1 — the poll-loop wiring has no test.** Mutation: in `body.py` replaced the trigger-dispatch
  `if crew_console.trigger_rule_runner is not None:` with `if False:` **and** dropped the
  `EffectorTable` → `enqueue_effector_table` branch; `test_body.py`,
  `test_rules_effector_action.py`, `test_crew_console_rules.py` stayed green (310 passed). Every
  other test drives `run_trigger_handlers` or the engine directly. Add one poll-loop test: a seat
  change fires a trigger, a bound rule executes a table, the switch is written.
- **R2 — `check_rules`' trigger dry run accepts any `effector.write`.** Its context's
  `request_effector_write` is `lambda …: ok`, so a trigger handler calling
  `effector.write("no_such_switch", "on")` passes offline and says "unable" in flight. The speech
  dry run reports exactly this (`test_each_kind_of_mistake_is_reported`, `no_switch`). E8 asks
  the offline check to catch handler mistakes; reuse the registry check and report it.
- **R3 — `implementation.md` does not name the decisions.** DoD's ledger reads U-ids there; add
  the mapping (the table above is the content).

### Optional Refinements
- `t.wait(1/0)` is rejected by the same `v > hi` test that rejects 61; a one-line `inf` case would
  pin it (standing finite-float rule, though the value comes from a rule file, not a wire).
- `_SinkHolder` is now used by trigger handlers on the poll thread as well as speech rules on the
  voice/REPL threads — same unlocked shape as before between voice and REPL; noted in
  `implementation.md`, not widened in kind.

### Verdict
NEEDS REVISION — three small fixes (one test, one tool check, one doc), no design change.

### Review Confidence
Full read of the diff (`src/belief/effector_engine.py`, `effector_sequences.py`,
`crew_console.py`, `body.py` hunks, `src/rules/*`, `tools/check_rules.py`, `switches.lua`, tests,
README). Self-review: the read is not independent.

---

### Re-review (round 2, fixes R1–R3)

Self-review again; checked by mutation, not by reading the fix.

- **R1 resolved.** `tests/test_body_trigger_rules.py` drives the real poll loop. Three mutations
  of `body.py`, each red on that test and restored by checksum: enqueue branch dropped; trigger
  dispatch disabled; role hard-coded `"pilot"` (the `seat-pilot` binding is `copilot`, so a
  stale or wrong role read fails it — this also pins E2).
- **R2 resolved.** A trigger handler's `effector.write("no_such_switch", "on")` is now reported by
  `check_rules.py` (`test_trigger_rule_mistakes_are_reported`).
- **R3 resolved.** `implementation.md` "Decisions built" names U1–U13, D-A, D-B with their stage.
- Optional `t.wait(1/0)` case added.

Checks: ruff format/check clean, `mypy src` clean, `fast-tests.sh body-layer` 3360 passed, 4
xfailed, 1 failed in `test_mission_reading_client.py` — a different test from round 1's failure
in the same module. The module is untouched by this branch, uses a 2 s `_wait_for`, and passes
alone and together with `test_body.py` (289 passed): a load-timing flake, pre-existing. Worth a
backlog note; not this branch's.

### Verdict (round 2)
APPROVED
