### Performance Review

Batch: Stages 1–4 · `af5eacae`(main)…`2b96a9fc` (`main...HEAD`, branch base `b0305ac7`)

2026-12-15, main loop performing the Performance Reviewer role (`/non-agentic-workflow`) —
**self-review**: performed from the diff and `plan.md` as written, not from an independent read.

Frequency classes (body-layer poll loop, `_DEFAULT_POLL_INTERVAL_S` = 1.0 s):

| Path | Frequency | Cost |
|---|---|---|
| `drain_fired` in poll loop | per poll | one `replace()` of `EffectorRunState` |
| `run_trigger_handlers` | per trigger firing (seat change, controls handover: a few per sortie) | linear scan of `trigger_handlers` (3 shipped) + ≤200,000 Lua instructions per handler |
| `advance` table-queue head | per poll; no-op when queue empty | `_run_rows` on one table — same loop as a `.md` run, moved verbatim |
| `enqueue_table` / `make_effector_table` | per `effector.execute` | O(rows) registry check + `_compute_read_args` |
| `_make_sequence_api` (compiles `_SEQUENCE_PRELUDE`), `_build_param_table` | per rule-file load | load-time only |

### Findings

#### `drain_fired` rebuilds `EffectorRunState` every poll, even with nothing fired
- **Location:** `body.py` poll loop → `effector_engine.drain_fired`
- **Risk:** none at realistic scale. `advance` already copies four dicts and rebuilds the state
  every poll unconditionally (`.claude/agent-memory/performance-reviewer/project_effector_engine_replace_only_baseline_cost.md`);
  one more frozen-dataclass `replace()` at 1 Hz is marginal, not a new cost class.
- **Action:** MONITOR (no change). An `if not state.fired: return state, ()` early-out would remove
  it; not worth a re-entry into the Implementer → Reviewer loop.

#### Trigger handlers run Lua on the poll thread
- **Location:** `body.py` poll loop → `crew_console.trigger_rule_runner` → `run_trigger_handlers`
- **Risk:** a handler blocks the poll for its Lua run. Bounded: `RULE_DISPATCH_INSTRUCTION_BUDGET`
  (200,000 instructions, low milliseconds) per handler, and the Python callbacks it can reach do no
  network I/O — `mark.*` queues elevation (`queue_mark_elevation`), `effector.write`/`execute`
  append to `pending_effector_writes`, `param.*` read console state. The shipped
  `switches.lua` handlers are a few dozen instructions each. Firings are a few per sortie.
- **Action:** MONITOR. Would matter only if a future action did blocking I/O; that action would
  then be wrong on the voice thread too.

#### Serial table queue
- **Location:** `EffectorRunState.table_queue`
- **Risk:** queue depth is bounded by what rules execute; each table costs at most one write per
  poll (step delay) — the same shape as a `.md` run. Upper bounds on `t.wait` (60 s) and
  `step_delay_s` (10 s) keep one table from holding the queue for minutes.
- **Action:** none.

### Verdict
APPROVED — MONITOR
