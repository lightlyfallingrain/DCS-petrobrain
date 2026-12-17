## Security Deep Analysis: bl-b169-sight-on-mark

Batch: Stages 1–3 + review fix · `aa1b3da6..33688d61`

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game. **Self-review** — Security (Mode 2) performed by the main loop under `/non-agentic-workflow`;
the diff was read before any pattern hits.

### Dependency Status

No dependency change (no `pyproject`/requirements file touched).

### Code Findings

| File:Line | Pattern | Assessment | Action Required |
|---|---|---|---|
| diff, added lines | `eval`/`exec`/`dostring`/shell/`open`/`json.loads`/network/deserialisation | none in source; the two hits are test literals (`scan_point(...)`, `float(t)` on a loop index) — false positives | none |
| `rules/actions.py` `_param_observ` | new Lua-visible param | reads three in-process console fields, returns one of three fixed strings; takes no input from Lua | none |
| `config/rules/marks.lua` `scan_mark` | readback branch | uses existing sandboxed `param.*`; spoken text is fixed wording plus `digits(index)` of an already range-checked int | none |
| `belief/crew_console.py` | `pending_point_request` clears, `sight_aligned` | in-process state only; no new wire field, no parse | none |
| `body.py` | `sight_usable`, box legs | computed from telemetry already parsed and finite-checked upstream (`guidance_unit_state`, ownship, `scan_point_box` from a finite-checked task point) | none |

No new listener, endpoint, file path, subprocess, model-visible text or tool. No float enters from
outside the process in this diff.

### Passed to Reviewer

None.

### Verdict

APPROVED

### Required Fixes

None. No finding needed an ID (nothing filed, nothing left unfiled).
