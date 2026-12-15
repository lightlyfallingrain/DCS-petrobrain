## Definition of Done: lua-trigger-rules

2026-12-15, main loop performing the DoD role (`/non-agentic-workflow`). **Verdict scoped to tip
`ba763070`** for code and tests (later commits on the branch touch only docs, roadmap, notes,
agent memory and this report). Branch `feature/lua-trigger-rules`, base `main` at `b0305ac7`
(main now `af5eacae`: two housekeeping commits, no body-layer change).

### Code quality
| Check | Result |
|---|---|
| Subprojects touched (from `git diff --name-only main...HEAD`) | body-layer only |
| `fast-tests.sh --full body-layer` at `ba763070` | **4347 passed, 4 xfailed**, 94 s |
| `ruff check` | pass |
| `ruff format --check` | 2 files flagged, both `body-layer/research/*.md` code blocks, same on `main`, not this branch's |
| `mypy src` (106 files) | pass |
| `tools/check_rules.py` on shipped rules | `ok: 6 rule file(s) checked` |
| Debug output / TODO / breakpoint added in `src` | none |

### Scope and correctness
- Matches `plan.md` as amended (U13, Stage 3 matrix). No unplanned scope.
- Invariants: no DCS truth reaches rules — `param.*` reads Petrovich's belief and console state
  (`flight_authority_state`, `parked_flight_state.player_seat`). Sane values: `t.wait` ≤ 60 s,
  `step_delay_s` ≤ 10 s, both reject NaN/inf.

### Accepted decisions (U1–U13, D-A, D-B)
`accepted-items-ledger.sh` sees no `**U<n>` ids (the plan uses a table), so it passes without
checking; done by hand against `implementation.md` "Decisions built":

| Id | State |
|---|---|
| U1 tables in Lua, run by existing engine | built, Stage 1 (`_run_rows`, `make_effector_table`) |
| U2 migrate one by one, no clash handling | built, Stage 3 (README says so); three migrated (D-B) |
| U3 no `condition` column; `effector.get` later | built (rejected in `make_effector_table`); `effector.get` deferred to `[[BL-B95]]` |
| U4 serial tables | built, Stage 1 (`table_queue`) |
| U5 loops fine | built, Stage 4 (`switches.lua` loops) |
| U6 role pilot/copilot/any | built, Stage 2 |
| U7 no payload | built, Stage 2 |
| U8 flying()/flight_mode() | built, Stage 2 |
| U9 player starts in pilot seat | built, Stage 2 (`param.player_seat`) |
| U10 reload at restart is enough | nothing to build, as decided |
| U11 custom triggers later | deferred to `[[BL-B95]]`; `TRIGGER_NAMES` is the one place to extend |
| U12 `effector.sequence()` | built, Stage 2 |
| U13 stops only when the player flies | built, Stage 4 |
| D-A `effector.` namespace | built, Stage 2 |
| D-B three `.md` files migrated and deleted | built, Stage 4 |

### Testing
Core logic covered: `test_effector_engine_tables.py` (14), `test_rules_trigger_handlers.py` (29),
`test_body_trigger_rules.py` (poll-loop wiring, mutation-checked), `test_shipped_switch_rules.py`
(8), `test_check_rules_tool.py` extended. Two existing tests changed, both flagged and justified in
`implementation.md` (removed with their `.md` files, same assertions now on `switches.lua`).

### Reviews
- `review.md`: APPROVED round 2; R1–R3 resolved.
- `performance.md`: APPROVED — MONITOR, no change requested.
- `security-review.md`: APPROVED, no findings.
- **All four reviews were self-review** (same main loop as implementer).

### Acceptance boundary
Fixtures prove the rows are queued, ordered and written through the fake aircraft client. They
cannot show that DCS takes each switch position, or whether a switch change under Petrovich jerks
the controls (the BL-B160 crash). Mode 2 behaviour at a seat swap is unknown to DCS-side, not code.

### Acceptance
**PENDING (live).** Card: https://claude.ai/artifact/9zW7RuBkyPZVfGQcZAaDLU (source
`docs/acceptance/2026-12-15-lua-trigger-rules-card.md`), branch `main`. `[[BL-B161]]` carries
`#needs-flight`. The card's one runnable command, `cd run-scripts && ./check-rules.sh`, was run
(prints `ok: 5 rule file(s) checked` on current `main`; 6 after merge).

### Knowledge harvest
- `notes/lua-sandboxing-with-lupa.md`: weak-keyed ownership table in a trusted prelude for an
  unforgeable Lua builder; `error(msg, 2)` for the rule file's line.
- Recurring fix: R1 (poll-loop wiring untested) is the 7th occurrence of the "looks tested, is not"
  class; `.claude/agent-memory/dod/project_untested_wiring_pattern_caught_at_reviewer_not_dod.md`
  updated. Still caught at Reviewer by mutation, never at DoD.

### Roadmap
`body-layer/ROADMAP/BL-B161.md` (new, done, `#needs-flight`), backlog index line, `BL-B95.md`
pointer, root `ROADMAP.md` body-layer row. **Does this change the next milestone?** No change to
the order. It delivers the mechanism and the stops half of `[[BL-B160]]` (filed on
`feature/bl-b154-one-law`, not on `main`): when that branch merges, BL-B160 should point to
BL-B161 and keep open the pedal damper (user's to decide) and whether DCS moves the controls at a
seat change.

### Verdict
**PASSED**
