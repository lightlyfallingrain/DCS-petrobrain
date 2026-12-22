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
  - D1–D4: `belief/brain_commands.py` builds the catalogue from the loaded rules (`set_enabled_rule_ids(..., patterns)`).
    The hand list `BRAIN_COMMANDS` is removed. `set_mark_snail` is knowingly skipped (IRSA slot).
    Brain-layer offers one native `cmd_<rule>` tool per entry; the text `FINAL command` line is gone
    (written anyway → one correction round).
  - D3 adds `fence_in`/`fence_out` (user, 2026-12-22). Report and target filters take one where only (rules README).
  - D5: `brain_reply._validate_turn_command` (body) and `command_check.py` + one correction round (`decider.py`, brain):
    bad params, several calls, or a text command line. The error goes back as the call's `tool` result.
    Bad params at body give "Unable, no answer."
  - D6: `speech.contact_line` for brain tool results, header refs and the brain's "which one".
  - D7: one `num_ctx` (8,192) and keep-alive (60 min) for tool loop, picks and warm-up; no startup preload.
    Take-off sets `runner.brain_warm_pending`; the warm-up is asked once MI is out of `lookup`/`running`.
    Air start warms at once (U8).
  - `run-brain.sh` runs `--decider tool_loop`: body sends only addressed turns, and `ollama` answered them with
    BR-1's decider (2026-11-16 flight finding 1).
  - Tests: `test_brain_tool_loop.py`, `TestBrainCatalogueFromShippedRules`, `test_command_check.py`,
    `test_tool_loop_decider.py`, `TestBrainWarmUpGate` (both orders, duplicates).
- Stage 2a (D10, D11) built (self-review): `belief/brain_queries.py` + tools `get_route`, `get_briefed_areas`,
  `get_threats`, `get_between(target)`, `get_tasks`. Contacts keep range bands; waypoints/areas whole or half km.
  Corridor half-width tunable (2 km, agreed guess). Tests `test_brain_queries.py`. Bench 58/60, prompt 4,818 tokens.
- Stage 2b (D8, D9) and 2c (D12): not started.
- Stage 3 (D13): not started.

## Qwen3 4B measurements (2026-12-22)

Benches: `brain-layer/tools/br2_bench.py` (12 E18 cases), `shared_residency_bench.py`.

| Run | Result |
|---|---|
| Text `FINAL command` (before) | 1/36 exact first replies |
| Native prototype, first reply only | 25/36 |
| Native `ToolLoopDecider` + correction round + prompt fixes | 35/36 (3 runs), 60/60 (5 runs) |
| Latency after representative warm-up | first command 0.44 s, median 0.48 s, max 1.24 s, no timeouts |
| Representative warm-up (cold load + prompt) | 8.7–9.6 s, discarded |
| Alternating 12 commands / 12 picks | one runner at 8,192 tokens throughout; commands 12/12 (median 0.51 s); picks 10/12 (first 0.42 s, median 0.26 s) |

- Prompt fixes found by the bench: refusal reasons list `FIXED_COMMAND_ONLY` first, with order examples; the
  target/descriptor correction says what to send.
- 4,096-context native requests all failed with HTTP 400 (prompt ~4,750 tokens).
- Speech alone scored 30/36 at both 2,048 and 8,192. Pick misses are pick judgement (BL-B174), not residency.
