# Lua trigger rules — plan

2026-12-15, main loop (user: *"Design the change, do it yourself, do not use agents."*). Inputs:
`explore-notes.md` (three rounds, user's words verbatim), `alignment.md` (goal check, CONCERNS — see
"Alignment carried over" below for what still holds after round 3). Subproject: body-layer only.

## Goal

Rule files bind handlers to effector triggers. A handler builds an **effector table in Lua** and
hands it to the **existing table engine**, which runs it exactly as it runs a `.md` sequence file
(self-check, readback, wait rows, `petrovich-says`, step delay). Lua `if` replaces the table's
`condition` column. Over time every `.md` table moves to Lua, one by one; then the `.md` format
and its loader are removed.

```lua
when.trigger("seat-pilot", "any", function()
  local t = effector.sequence()
  if param.flying() == "player" then
    t.row("p_spuu_power", "on")            -- stops on for the player
  end
  t.row("p_pedal_damper", "on")
  t.row("p_pedal_damper_cover", "closed")
  effector.execute(t)
end)
```

## Decisions from the conversation (user's words in `explore-notes.md`)

| # | decision | source |
|---|---|---|
| U1 | Tables are built in Lua and run by the existing engine — no second write path, no second file format long term | round 3 |
| U2 | `.md` tables migrate one by one; formats coexist meanwhile; **no clash handling** between a `.md` and a Lua table | round 3 Q1 |
| U3 | Lua tables have **no `condition` column** — Lua `if` does it. `effector.get` (live switch read) is later | round 3 Q2 |
| U4 | Several `execute`s (one handler, or several handlers on one trigger) run **one after the other, in order**; no parallel Lua tables | round 3 Q3 |
| U5 | Loops in rule files are fine | round 3 Q4 |
| U6 | Role on `when.trigger`: `pilot` / `copilot` / `any`, Petrovich's seat, same meaning as `.md` `petrovich-role` | round 1 Q5 |
| U7 | Handler gets no payload; reads state through functions | round 1 Q3 |
| U8 | Rules are two-way on who flies: player or Petrovich, **mode 1 or mode 2** — *"when petrovich in Mode 1 or Mode 2. my `ingore mode 2` means do not build any special rules for Mode 2 handling. Rules (and effectors) still run in Mode 2."* Plus *"param.flight_mode() =1/2/none"* | round 2 Q5, corrected 2026-12-15 after plan review |
| U12 | Builder is `effector.sequence()` (*"rename `effector.sequence()` to `effector.sequence()`"*) | 2026-12-15, plan review |
| U9 | **Mission always starts with the player in the pilot seat, holding the controls** — so params have a known value from the start; no `unknown` | 2026-12-15, after round 3 |
| U10 | Reloading rules at body-layer restart is enough — no ordering work between the mission-restart reload and `mission-start` | 2026-12-15, after round 3 |
| U11 | Custom triggers later; the design must not block them | round 1 Q4 |
| U13 | Mode 2 and the stops: *"stops: in mode 2, do nothing. Let DCS handle it the way it has been coded to do."* — `seat-pilot` writes the stops only when the player flies; in mode 2 (and mode 1) no stops row | 2026-12-15, plan check Q-P1 |

## Decisions settled at plan review (2026-12-15)

- **D-A Namespace: `effector.sequence` / `effector.execute`** — **user: as recommended.**
  `effector.write` already exists, so one namespace keeps every switch call in one place.
- **D-B Ship the first migration in this slice — user: yes.** Stage 4 below moves `controls-to-petrovich`,
  `controls-to-player` and `seat-pilot` into `config/rules/switches.lua` as `any`-role handlers
  that branch on `param.flying()`, and deletes those three `.md` files. That is also the fix for
  alignment finding 1 (today they do not run with you in the operator seat, and `seat-pilot`
  turns the stops on under Petrovich). You said you will test and adjust the rule content; this
  gives you a starting point that is no worse than today.

## Design overview

```mermaid
flowchart LR
  subgraph poll["body.py poll (one thread)"]
    F["fire_trigger(T)<br/>(existing ~14 sites, unchanged)"] --> Q["EffectorRunState.fired += T"]
    Q --> D["drain fired:<br/>run_trigger_handlers(T, role=seat now)"]
    D -->|"effector.execute(t)"| P["pending tables (ctx closure)"]
    S["speech rule effector.execute(t)<br/>(speech thread)"] --> P
    P --> E["enqueue_table → table_queue (serial)"]
    E --> A["advance()"]
  end
  subgraph engine["effector_engine.advance — same row runner for all"]
    A --> R1["trigger runs (.md files)"]
    A --> R2["head of table_queue (Lua tables)"]
    A --> R3["ad hoc writes (effector.write)"]
    R1 & R2 & R3 --> X["_run_rows / _execute_switch_row"]
  end
```

**Data a Lua table becomes** — `EffectorTable(rows, read_args, step_delay_s, label)`, where `rows`
are the existing `SwitchRow` (condition always `None`, comment `""`) and `WaitRow`, and `read_args`
is computed by the existing `_compute_read_args`. Nothing downstream can tell where the rows came
from — that is U1.

### Lua API (rule file side)

| call | meaning |
|---|---|
| `when.trigger(trigger, role, handler)` | bind; `trigger` a trigger name (string), `role` `pilot`/`copilot`/`any`. Several bindings per trigger allowed. No id (nothing references a trigger rule by id) |
| `effector.sequence([{step_delay_s = n}])` | new builder; `step_delay_s` as the `.md` header (default the tunable `EFFECTOR_SEQUENCE_STEP_DELAY_S`) |
| `t.row(effector, value [, says])` | append a switch row; **validated immediately** against the aircraft registry — an unknown effector or value is a rule-file error at that line |
| `t.wait(seconds)` | append a wait row; same bounds as `wait_s(...)` in `.md` |
| `effector.execute(t)` | hand the rows to the engine; returns at once; empty table is a no-op |
| `param.flying()` | `"petrovich"` when `fd_mode` is `m1` or `m2`, else `"player"` (U8). `taking` (take in progress) reads `"player"` — main-loop reading, the take's own `controls-to-petrovich` fires when it lands in mode 1 |
| `param.flight_mode()` | `1` (`m1`), `2` (`m2`), `nil` otherwise — Lua `nil` is "none" (U8) |
| `param.player_seat()` | `"pilot"` / `"operator"`; unknown (before first telemetry) reads `"pilot"` (U9) |

`effector.execute` works from a `when.speech` handler too (same pending list as `effector.write`).
`say(...)` in a trigger handler is spoken like a table's completed-row line.

### Runtime rules

- **When handlers run** — once per `fire_trigger` call (alignment E1), on the poll thread, just
  before `advance`. A trigger fired after `advance` in a poll (ATGM actions) dispatches next poll.
- **Role** — read fresh (`current_crew_state().seat`) at dispatch, the same read `advance` uses,
  so it is the seat **after** a seat change (E2).
- **Order** — handlers in load order (file name, then declaration); `execute` calls in call order;
  the queue runs one table at a time (U4). `.md` trigger runs and ad hoc writes run alongside, as
  today (U2: no clash handling).
- **Failure** — a handler's Lua error: "Action file error." once, logged; its already-executed
  tables still run, other handlers on the same trigger still run (BL-17 failure model, E6). A bad
  `when.trigger` (unknown trigger or role, wrong arity) is a load error for that binding only.
- **Mission reset** — the queue is part of `EffectorRunState`, so the existing reset drops it.
- **Custom triggers (U11)** — bindings are keyed by trigger **name**; today a name is validated
  against `EffectorTrigger`. A later `trigger.fire(name)` adds names, nothing else changes.

### What changes in the engine (reuse, not a copy)

`advance`'s per-trigger loop body becomes `_run_rows(cursor, rows, read_args, step_delay_s, label,
…shared per-poll state…)`. Trigger runs call it as before (pending re-fire stays outside it); the
Lua table queue calls it for its head entry. `_execute_switch_row` is untouched.

## Stages

Each stage: body-layer checks (`ruff format`, `ruff check`, `mypy --strict`, `fast-tests.sh`).

### Stage 1 — engine: table queue

- `effector_sequences.py`: `EffectorTable` dataclass; `make_effector_table(rows, step_delay_s,
  label, registry)` (computes `read_args`).
- `effector_engine.py`: extract `_run_rows`; `EffectorRunState.table_queue: tuple[_TableRun, ...]`
  and `fired: tuple[EffectorTrigger, ...]`; `enqueue_table(state, table, now_sim)`;
  `fire_trigger` appends to `fired`; `drain_fired(state) -> (state, triggers)`; `advance` runs the
  queue head after trigger runs, before ad hoc writes.
- Tests: existing engine tests pass unchanged (the extraction is behaviour-neutral); a queued table
  writes, waits, self-check-skips, speaks `says`; two tables run serially; a table and a `.md` run
  both progress; reset drops the queue.

### Stage 2 — rules: `when.trigger`, builder, params

- `engine.py`: `when.trigger` registration → `RuleSet.trigger_handlers` (load order);
  `run_trigger_handlers(rule_set, trigger, role, sandbox) -> TriggerOutcome(lines, error)`.
- Trusted Lua prelude (like `_COORD_PRELUDE`) for the builder: `sequence`, `t.row`, `t.wait`
  calling raw validation actions; `effector.execute` a Python callable walking the Lua rows (same
  technique as `_coerce_patterns`).
- `actions.py`: `ActionContext.validate_effector_row` and `request_effector_table` closures (None →
  `UNKNOWN_EFFECTOR` / no-op, like `request_effector_write`); `param` namespace reading
  `ctx.console.current_crew_state()` / `flight_authority_state`.
- Tests: load errors for bad bindings; dry handler run producing the expected `EffectorTable`;
  role filtering (`pilot`/`copilot`/`any`); a failing handler does not stop the next one; row
  validation errors carry the rule file's line.

### Stage 3 — wiring and offline check

- `body.py`: closures for the two ctx fields (registry lives there); before `advance`: drain
  `fired`, run handlers, speak lines / "Action file error.", drain pending tables into
  `enqueue_table`.
- `tools/check_rules.py`: dry-run every trigger handler across `player_seat` (2) × who flies
  (player / Petrovich mode 1 / Petrovich mode 2 — 3, so `flight_mode()` is exercised; plan check
  finding 1) with role `pilot` and `copilot`; report errors as for speech handlers (E8).
- Docs: `config/rules/README.md` section "Trigger rules and effector tables";
  `config/sequences/triggers.md` notes rules bind the same names.

### Stage 4 — first migration (D-B: yes)

- `config/rules/switches.lua`: `controls-to-petrovich`, `controls-to-player`, `seat-pilot` as
  `any`-role handlers; SAU presses via a loop helper; `seat-pilot` stops-on only when the player
  flies — in mode 2 the stops are left to DCS (U13). Delete the three `.md` files. `#needs-flight`: you verify the switch sets in DCS.

## Alignment carried over

- Still holds: E1, E2, E3 (content is yours), E6 (restart reload; U10 narrows it), E7, E8, E9.
- E4 answered by U9: params are always known; `taking` reads as player, mode 2 as Petrovich (U8).
- E5 / finding 2 (momentary press) solved by `t.wait` in a Lua table — the engine waits, Lua does
  not. Finding 3 (table vs rule timing) accepted for the transition (U2).
- Superseded: round-2 "rule runs a named table" and "flag clash in `check_rules`".

## Not in this slice

Custom triggers / `trigger.fire`, `effector.get`, coroutines/waiting in Lua, removing the `.md`
loader (after the last table migrates), new `.md` features.

## Inspect-and-adapt

When the last `.md` table has moved, remove `effector_sequences` file loading, `run-on-trigger`,
and the trigger-run half of `advance`; the queue becomes the only table path.
