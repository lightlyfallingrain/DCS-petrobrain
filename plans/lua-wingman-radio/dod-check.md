# Lua wingman radio commands

DoD verified `818395fd9ebbc811a30044fba8407f687a38d290` against `e69795e9ba51ecb17e088145e9deca3f471a1fe2`. **PASSED**.

- E1 and U1. Both shipped Lua handlers own their action and readback. The production radio dispatcher runs custom handlers through the same path. Edited-handler and custom-rule regressions verify that Lua controls whether each request happens and what the wingmen say.
- E2. The live exchange sends the readback on the old frequency before retuning its sender. The HTTP loopback and reply tests cover unavailable presets, failed sends, stale traffic, member replacement, reply order and explicit destination check-in. The concurrency, malformed-input and trigger regressions cover the resolved review findings.
- E3 and E4. Whole-flight scope, spacing, one immediate native attempt, native failure readback and the existing queued Lua setter passed. Native formation waits for the send result within the Lua handler. Performance and security approved that bounded tradeoff.

Independent Body Layer format, lint, types, collection and changed-file checks passed with 1,825 tests. The completed full suite at `858a5e30b81284fcc0983ce5fc73842819e8f323` passed 5,397 tests with one skip and four expected failures. Body Layer and the command map are byte-identical between that revision and the tested tip. Eight Radio service tests passed.

Lua syntax, all 14 shipped rule files, generated defaults, the byte-identical adapter rule fixture, the 89-token command map, decision ledger, roadmap entry consistency and whitespace passed. The optional legacy tag scan produced the same existing BL-17 link flag on main and the feature. RA-2 and WB-B3 describe the Lua actions and remain closed. Verification was offline.

Next action is local integration into `main`.
