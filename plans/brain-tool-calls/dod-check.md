# BR-2 DoD (self-review, `/non-agentic-workflow`)

**PASSED** for `feature/br2-lua-free-text` at `e720d079` against `experiment/codex` (`bfce6eb9`, merge-base).
Not independent: the user's approval is needed before integration without an independent DoD.

## Requirements

| Item | Delivered | Evidence |
|---|---|---|
| U1–U4 | Earlier merge `e804b686`; U2 → D3 over Lua rules | Stage 1 tests |
| U5, D1–D5 | Native `cmd_<rule>`, catalogue from rules, eligibility, slot schema, two-sided validation | Stage 1 review (P1 fixed `d3c9ac47`) |
| U6–U8, D7 | Shared `num_ctx`/keep-alive. Warm-up after take-off plus MI, in both orders, deduplicated. Air start warms at once. | `test_body.py` warm tests |
| D6 | Crew words in tool results and "which one" | `speech.contact_line` tests |
| D8–D10 | `say` with code-rendered refs. Rejects position and side words (F1). D9 list fallback handles overlapping lists (F2). Threats ordered by danger tier. | `review.md` |
| D11 | `get_route`, `get_briefed_areas`, `get_threats`, `get_between`, `get_tasks` | `test_brain_queries.py` |
| D12 | Cut part resumes re-rendered; new question drops it | `test_say_cut_by_an_urgent_callout_*` |
| U9, D13 | `scan_between`, `scan_from_here`, `scan_route_waypoint`; corridor box per poll | `test_rule_waypoints_lua.py`, `test_body.py` line-scan tests |
| E3 | Brain command = voice path effect | differential tests in `test_brain_tool_loop.py` |

The accepted-items ledger accounts for every ID. The review and risk review are approved at
`494905ab`. F1 and F2 are resolved.

## Checks run

| Subproject | Format/lint/types (`--verify`) | Tests |
|---|---|---|
| body-layer | pass | full suite 4,822 passed, 4 xfailed (`494905ab`; `e720d079` adds docs only) |
| brain-layer | pass | full suite 149 passed |
| audio-adapter | pass | full suite 1,029 passed, 2 skipped |

Lua rules were exercised through body-layer's `test_rule_*` tests. The committed state is clean, apart
from the root's unrelated untracked `audio-adapter/data/`. The roadmap entry is updated.
`run-brain.sh` runs `--decider tool_loop`. The `render_brain_ref` wiring is in `body.py`.

## Limits

- No live DCS or end-to-end Ollama run in this DoD. Bench figures are from implementation (2026-12-22)
  and were not rerun. No live acceptance was agreed; flight feedback is triaged in batches.
- The command map is stale: `scan_between`, `scan_from_here` and `scan_route_waypoint` are missing.
  The merge skill redraws it on `experiment/codex`.
