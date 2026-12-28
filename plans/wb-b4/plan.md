# WB-B4 temporary stock Cover Me

Architect reviewed revision `ebf4b895`. Verdict **READY TO IMPLEMENT**. The synced stock Export.lua reference lists Cover My Six as `LoSetCommand` action 119. The wingman radio dispatcher handles flight-level commands once before entering per-recipient handling. The aircraft command socket handles one-shot player inputs from Export.lua.

## Acceptance

- A recognized “<callsign>, cover me” with a valid radio recipient sends one stock Cover Me request. Several eligible recipients still produce one dispatch. A missed or invalid call produces none.
- The shortcut requests cover from the flight under stock DCS semantics. Any Wingbrain readback describes a flight-wide request. A known send failure reports inability.
- The roadmap records the flight-wide workaround and keeps callsign-specific dispatch open for improvement.

## Design

1. Register `wingman_cover_me` as a wingman speech rule in the existing Lua rules. Handle its token once in `WingmanRadio` before per-wingman dispatch, using the existing recipient and reply paths. Wire a zero-argument aircraft request from the body-layer composition root. Keep Wingbrain goals and task ownership as they are.
2. Add a dedicated fixed-action `POST /command/cover_me` using the existing aircraft client and collector loopback UDP sender. Accept only an empty JSON object and send a single `cover_me` op. Report transport failure through existing command errors. Use the existing Export dispatch table and a guarded one-shot `LoSetCommand(119)` in the canonical effectors module. The op carries no caller-specified ID, value, target, or retry state.
3. Exercise the normal matched radio command with a single recipient and with multiple recipients, rejection with no eligible recipient, and send failure. Exercise HTTP/sender binding and Lua dispatch offline, then run both subproject checks and full suites. Check the command map tooling for the new vocabulary.

Live Mi-24P acceptance, Easy Communications behavior, and overlap with a running Wingbrain task remain unverified. The stock Export reference lists command 119 among discrete actions, and its example invokes a discrete action with the command number alone. Existing UDP success reports transport submission, so it cannot establish that the game executed the shortcut.

## Decisions Requiring User Input

**U1 Dispatch scope.** **Answered:** Use the stock flight-wide shortcut temporarily and mark it for replacement with addressed dispatch.

Next action is implementation and offline verification.
