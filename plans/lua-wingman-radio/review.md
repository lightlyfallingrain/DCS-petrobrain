# Lua wingman radio commands

Reviewer checked `858a5e30b81284fcc0983ce5fc73842819e8f323` and the corrective code at `9d21945eef2a96d7a1a6ed34270a42e742e5f625`. **APPROVED**.

- U1 and E1. The shipped handlers choose the action and acknowledgement in Lua. Tests verify edited handlers can decline both actions and custom handlers can use them with their own readbacks.
- E2. Each speech handler and immediate listener gets its own dispatch's radio actions. The context resets on exit, and delayed events start with no radio capabilities. The concurrent regression shows a crew rule can neither resolve a radio preset nor request formation while a live radio handler is paused. An independent nested ordinary-dispatch probe also passed. The reply callback preserves old-frequency transmission before retune. Oversized positive and negative slots are declined before Lua conversion. Boundary probes accepted valid channels through the briefing maximum and silently declined both in-range integers above that maximum and integers outside Lua's range.
- E3 and E4. Whole-flight scope, single immediate native request, failure readback and the existing queued formation setter remain covered.

Independently ran 228 focused tests. Lua syntax, command map, decision ledger and whitespace checks passed. Verification was offline. Next action is performance and security review.
