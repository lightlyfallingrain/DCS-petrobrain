# BR-2 — implementation

## U-ID coverage

| ID | State | Where |
|---|---|---|
| U1–U4 | Built, merge `e804b686`; U2 now D3 over Lua rules; U1 revised by BL-B174 | `crew_console.py`, `speech.py`, `server.py` |
| U5 | Built (self-review) | `decider.ToolLoopDecider`, `tool_loop_prompts.native_tools` |
| U6 | Built (self-review) | `ollama_client.SHARED_*`, `--num-ctx` |
| U7 | Built (self-review) | `body._warm_brain_when_due`, `ToolLoopDecider.warm_up` |
| U8 | Built (self-review) | `body._warm_brain_now` at `MISSION_START_IN_AIR`; `test_brain_warms_at_once_on_an_air_start_and_again_on_takeoff` |

## Stages (this plan)

- Stage 1 built (self-review); body-layer and brain-layer `subproject-checks.sh --verify` pass.
  - D1–D4: `belief/brain_commands.py` builds the catalogue from the loaded rules; `set_mark_snail` skipped (IRSA slot).
    One native `cmd_<rule>` tool per entry; no text `FINAL command` line.
  - D3 adds `fence_in`/`fence_out` (user, 2026-12-22). Report and target filters take one where only (rules README).
  - D5: `brain_reply._validate_turn_command` (body), `command_check.py` + one correction round (brain).
  - D6: `speech.contact_line` for brain tool results, header refs and "which one".
  - D7: one `num_ctx` (8,192) and keep-alive (60 min) for tool loop, picks and warm-up; no startup preload.
    Take-off sets `runner.brain_warm_pending`; the warm-up is asked once MI is out of `lookup`/`running`.
    Air start warms at once (U8).
  - `run-brain.sh` runs `--decider tool_loop` (`ollama` answered addressed turns with BR-1's decider).
- Stage 2a (D10, D11) built (self-review): `belief/brain_queries.py` + tools `get_route`, `get_briefed_areas`,
  `get_threats`, `get_between(target)`, `get_tasks`. Contacts keep range bands; waypoints/areas whole or half km.
  Corridor half-width tunable (2 km, agreed guess). Briefed areas are `BRIEFED_n` (`AREA_n` is an attention area).
- Stage 2b (D8, D9) built (self-review): `FINAL say` → `brain_reply._validate_turn_say`, `CrewConsole._render_turn_say`,
  `tool_api.render_ref`. Code appends "and N more" (the model writes no number); a type name's digits are allowed.
  Up to 5 refs: 4 items + the point named. One of several candidates → "which one?" (D3).
  A contacts answer naming an area is spoken as a `say`. Bracketed refs parse as a ref list.
  - Finding: native tools broke every round after a lookup (model re-called the tool; no question was answered).
    Earlier steps now replay as native tool calls and results (`tool_loop_prompts.step_messages`).
- Stage 2c (D12): not started.
- Stage 3 (D13): not started.

## Qwen3 4B measurements (2026-12-22)

Benches: `brain-layer/tools/br2_bench.py`, `shared_residency_bench.py`.

| Run | Result |
|---|---|
| Text `FINAL command` (before) | 1/36 |
| Native `ToolLoopDecider` + correction round + prompt fixes | 35/36 (3 runs), 60/60 (5 runs) |
| Latency after representative warm-up | first command 0.44 s, median 0.48 s, max 1.24 s, no timeouts |
| Representative warm-up | 8.7–9.6 s, discarded |
| Commands + 4 round-1 `say` cases (2b) | 79/80 (5 runs); say 19/20; prompt 4,994 tokens |
| Alternating 12 commands / 12 picks | one runner at 8,192 tokens throughout; commands 12/12 (median 0.51 s); picks 10/12 (first 0.42 s, median 0.26 s) |

- Prompt fixes found by the bench: `FIXED_COMMAND_ONLY` listed first; corrections say what to send; list answers use `say`.
- 4,096 context fails (HTTP 400): the prompt is ~5,000 tokens.
- Pick misses are pick judgement (BL-B174), not residency.
