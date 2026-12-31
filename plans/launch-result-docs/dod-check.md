# Launch result documentation definition of done

**FAILED** in Codex light mode at `466b4bc06ac0893d320234607e0f984264b69db1`.

- The normal return fields, string key and readback variants match `_command_action` and `_handle_launch`. The diff is confined to the requested API entry. Whitespace checks and all four existing launch tests passed independently.
- The Lua-facing API raises a refusal with reason `NOT_READY` outside the `launch` speech rule. The action wrapper converts the Python result with `ok = false` into `RuleUnable` before returning to Lua. The documentation currently promises a Lua table in that case.
- No runtime, performance, security or roadmap change is required. Correct the scope-refusal sentence and verify the revised documentation before integration.
