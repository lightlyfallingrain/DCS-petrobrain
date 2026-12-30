# Definition of Done

- Independent DoD, Codex light workflow. **PASSED** at `9bfb0bb13861052803bb7e23aa4e69ffae293678` against `main` at `31840afd9c529ea5fe61a9aea531294caaf53e69`.
- `--debug-log` defaults off and prints built-in and custom triggers as they fire, including delayed custom delivery. Lua speech handlers log their existing rule IDs at dispatch. Missing and aircraft-ineligible speech rules produce no trace. Trigger handlers have no separate IDs.
- The trace escapes control characters and emits only trigger names and rule IDs. Disabled tracing skips formatting and I/O. Enabled tracing writes once per firing or speech handler invocation and uses existing dispatch limits. An offline probe confirmed that a broken stdout pipe leaves a rule readback intact.
- Independently ran the body-layer verification script. Format, lint, types, test collection and affected tests passed with 3,777 passed and 4 expected failures. CLI help shows the switch. An offline poll-loop probe verified that both flag settings survive a mission restart.
- The change qualifies as a bounded diagnostic. No roadmap entry or live check applies. The feature is approved. The orchestrator must wait for a clean `main` checkout before integration because it contains user rule edits.
