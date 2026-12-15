## Security Deep Analysis: lua-trigger-rules

Batch: Stages 1–4 · `af5eacae`(main)…`2b96a9fc` (`main...HEAD`, branch base `b0305ac7`)

2026-12-15, main loop performing the Security role, Mode 2 (`/non-agentic-workflow`) —
**self-review**: performed from the diff as written, checklist item by item, not from an
independent read.

### Dependency Status
No dependency change (no `pyproject.toml`/requirements in the diff; `lupa` already in use).

### Attack surface
The feature adds a **Lua → Python boundary**, not a network one. Rule files come only from the
local `--rules-dir` (`body.py` `_load_rules`); no HTTP endpoint accepts rule text or reloads rules.
Triggers fire from telemetry the poll loop already reads; a LAN peer spoofing that telemetry could
at most fire the owner's own rules — the non-issue class (user, 2026-11-28).

### Code Findings
| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| `rules/engine.py` `_make_sequence_api.submit` `float(wait)` | numeric conversion at Lua→Python boundary | `rows` is closure-private to `sequence()`; only `t.wait` writes a wait, after `bad_number` rejects non-number, NaN (`v ~= v`), `< 0`, `> 60` (so ±inf too). Tests cover `0/0`, `1/0`. No `int()` (the `project_nan_infinity_int_conversion_at_lua_action_boundary` class does not recur). | none |
| `rules/engine.py` `submit` `float(step)` | same | `step` validated by the same `bad_number` in `sequence()` (`> 10` rejected, NaN rejected); `isinstance` guards the Python side. | none |
| `rules/engine.py` `_SEQUENCE_PRELUDE` | trusted Lua (`setmetatable`) | Runs via `sandbox.trusted_function`, like `_COORD_PRELUDE`. `owned`, `rows`, `validate`, `submit` are locals — a rule cannot reach them, forge an owned table, or bypass row validation by reassigning `t.row`. `execute` rejects any table not built by `sequence()`. | none |
| `rules/engine.py` `run_trigger_handlers` `except Exception` | broad catch | Intentional, mirrors `run_rule`: any handler failure (incl. budget exceeded, Lua memory cap 64 MB) becomes "Action file error.", never a dead poll loop. Each handler gets its own instruction budget. | none |
| `rules/engine.py` `submit` row `says` | text to speech | Type-checked `str`, truncated to `MAX_SAY_LEN`; goes to TTS, not to an LLM — no prompt-injection path. | none |
| `tools/check_rules.py` `RuleSet.load` / `except Exception` | offline CLI over a local dir | Developer tool, reports every failure; no network input. | none |

Not filed, intentionally: a rule may `execute` many tables in one run (bounded only by the
200,000-instruction budget), queuing minutes of switch writes. The only author of rule files is
the owner, on local disk; this is a config mistake with player-facing effect, not an attack path.

### Passed to Reviewer
- `_SinkHolder.lines` is now swapped from the poll thread (trigger handlers) as well as the
  voice/REPL threads; lupa's lock serialises Lua calls but not the Python-side swap, so two
  concurrent runs could mix spoken lines. Pre-existing shape (`implementation.md`, Notable
  Discoveries), one more thread.

### Verdict
APPROVED
