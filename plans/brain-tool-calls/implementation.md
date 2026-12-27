# BR-2 — implementation

## U-ID coverage

| ID | State | Where |
|---|---|---|
| U1–U4 | Built, merge `e804b686`; U2 now D3 over Lua rules; U1 revised by BL-B174 | `crew_console.py`, `speech.py`, `server.py` |
| U5 | Built (self-review) | `decider.ToolLoopDecider`, `tool_loop_prompts.native_tools` |
| U6 | Built (self-review) | `ollama_client.SHARED_*`, `--num-ctx` |
| U7 | Built (self-review) | `body._warm_brain_when_due`, `ToolLoopDecider.warm_up` |
| U8 | Built (self-review) | `body._warm_brain_now` at `MISSION_START_IN_AIR` |
| U9 | Built (self-review) | Stage 3 below |

## Stages (this plan)

- Stage 1 built (self-review); body-layer and brain-layer `subproject-checks.sh --verify` pass.
  - D1–D4: `belief/brain_commands.py`: one native `cmd_<rule>` per loaded rule (not `set_mark_snail`, IRSA).
  - D3 adds `fence_in`/`fence_out` (user, 2026-12-22).
  - D5: `brain_reply._validate_turn_command` (body), `command_check.py` + one correction round (brain).
  - D6: `speech.contact_line` for brain tool results, header refs and "which one".
  - D7: one `num_ctx` (8,192) and keep-alive (60 min) for tool loop, picks and warm-up; no startup preload.
    Warm-up after take-off once MI is out of `lookup`/`running`; air start at once (U8).
  - `run-brain.sh` runs `--decider tool_loop`.
- Stage 2a (D10, D11) built (self-review): `belief/brain_queries.py` + tools `get_route`, `get_briefed_areas`,
  `get_threats`, `get_between(target)`, `get_tasks`. Briefed areas are `BRIEFED_n` (`AREA_n` is an attention area).
- Stage 2b (D8, D9) built (self-review): `FINAL say` → `brain_reply._validate_turn_say`, `CrewConsole._say_lines`,
  `tool_api.render_ref`. Code appends "and N more"; type-name digits allowed; one of several → "which one?".
  - Finding: native tools broke every round after a lookup (the model re-called it). Fix: earlier steps replay
    as native tool calls and results (`tool_loop_prompts.step_messages`).
- Stage 2c (D12) built (self-review): one line per ref, own playback id; a cut part re-queues the rest
  (`_resume_say`), re-rendered when free; a new question drops it.
- Stage 3 (D13, U9) built (self-review): `waypoints.lua` `scan_between`, `scan_from_here`,
  `scan_route_waypoint`; `point.scan_line`/`scan_from_here`; `scan_point` task + `line_start`;
  `gaze.scan_line_box`. Spoken width = full width. Corridor tunable now `belief.tools`.
  Binoculars keep the 30° cap: a side-on line gets its middle glassed.

## Qwen3 4B measurements (2026-12-22)

Benches: `brain-layer/tools/br2_bench.py`, `shared_residency_bench.py`.

| Run | Result |
|---|---|
| Text `FINAL command` (before) | 1/36 |
| Native `ToolLoopDecider` + correction round + prompt fixes | 35/36 (3 runs), 60/60 (5 runs) |
| Latency after representative warm-up | first command 0.44 s, median 0.48 s, max 1.24 s, no timeouts |
| Representative warm-up | 8.7–9.6 s, discarded |
| Commands + 4 round-1 `say` cases (2b) | 79/80 (5 runs); say 19/20; prompt 4,994 tokens |
| + 5 line-scan cases (Stage 3) | 56/63 (3 runs), median 0.55 s; misses: "watch the leg" → `watch_nearest`, "look along the line …" → `get_between` |
| Alternating 12 commands / 12 picks | one runner at 8,192 tokens; commands 12/12; picks 10/12 |

- Bench prompt fixes: `FIXED_COMMAND_ONLY` first; corrections say what to send; lists use `say`.
- Chaining a lookup into a command fails (route then bearing scan: 0/6), hence D13's rules.
- 4,096 context fails (HTTP 400): the prompt is ~5,000 tokens.
- Pick misses are pick judgement (BL-B174), not residency.
