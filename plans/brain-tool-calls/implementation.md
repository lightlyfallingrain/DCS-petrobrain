# BR-2 — implementation

## U-ID coverage

| ID | State | Where |
|---|---|---|
| U1 | Built, Stages 0–3, merge `e804b686` (no model call without the wake word). Revised for voice garbles by BL-B174 | `belief/crew_console.py`, `test_crew_console.py` |
| U2 | Built, merge `e804b686` (hand allowlist). Stage 1 re-implements it as D3 over the Lua rules | `belief/tool_api.py` → D3 |
| U3 | Built, merge `e804b686` (five "Unable, …" lines) | `belief/speech.py` |
| U4 | Built, merge `e804b686` (BR-B2, BR-B3 closed) | `brain-layer/src/server.py`, `ollama_client.py` |

## Stages (this plan)

- Stage 1 (D1–D7): not started.
- Stage 2 (D8–D12): not started.
- Stage 3 (D13): not started.
