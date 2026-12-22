# BR-2 — implementation

## U-ID coverage

| ID | State | Where |
|---|---|---|
| U1 | Built, Stages 0–3, merge `e804b686` (no model call without the wake word). Revised for voice garbles by BL-B174 | `belief/crew_console.py`, `test_crew_console.py` |
| U2 | Built, merge `e804b686` (hand allowlist). Stage 1 re-implements it as D3 over the Lua rules | `belief/tool_api.py` → D3 |
| U3 | Built, merge `e804b686` (five "Unable, …" lines) | `belief/speech.py` |
| U4 | Built, merge `e804b686` (BR-B2, BR-B3 closed) | `brain-layer/src/server.py`, `ollama_client.py` |
| U5 | Benchmark only | Native command dispatch pending |
| U6 | Measured only | Shared context and keep-alive pending |
| U7 | Pending | Verify MI completion signal and take-off ordering, then measure representative warm-up |

## Stages (this plan)

- Stage 1 remains open. On the text-command version, body-layer and brain-layer `subproject-checks.sh` passed.
  - D1–D4: `belief/brain_commands.py` builds the catalogue from the loaded rules (`set_enabled_rule_ids(..., patterns)`).
    The hand list `BRAIN_COMMANDS` is removed. `set_mark_snail` is knowingly skipped (IRSA slot).
  - D3 adds `fence_in`/`fence_out` (user, 2026-12-22). Report and target filters take one where only (rules README).
  - D5: `brain_reply._validate_turn_command` (body) and `command_check.py` + one correction round (`decider.py`, brain).
    Bad params give "Unable, no answer."
  - D6: `speech.contact_line` for brain tool results, header refs and the brain's "which one".
  - D7 still uses separate settings. The current startup warm-up must change.
  - Tests: `test_brain_tool_loop.py` (voice-vs-brain `report left`, bad/missing params, fixed-only/flight rules,
    callout words); `TestBrainCatalogueFromShippedRules`; `test_command_check.py`; decider retry tests.
- Stage 2 (D8–D12): not started.
- Stage 3 (D13): not started.

## Qwen3 4B measurements (2026-12-22)

- At 8,192 tokens the native prototype scored 25/36 exact first replies against 1/36 for text commands.
  Native prompts used 4,742–4,756 tokens. All 4,096-context native requests failed with HTTP 400.
  Check extra target fields, multiple calls and incorrect refusal reasons.
- Speech alone scored 30/36 at both 2,048 and 8,192 with ~202 ms median. Shared context cost ~945 MiB more.
  Across six alternating pairs, median speech latency fell from 1,117 to 258 ms. With minimal warm-up
  the first shared-context command and following speech request timed out. Representative warm-up remains untested.
