# Launch single readback definition of done

**PASSED** in Codex light mode at `78b1830feb6789bbd2161f18453fbd5fe6f21f01`.

- The `launch` speech rule reads the sole response directly from its string key `"1"`. The rule retains its single action call and speech registration. The command-map diff refreshes the rules hash.
- Independently passed 85 focused tests, including shipped-rule dispatch for successful, missing-link and pilot-seat readbacks. All 14 Lua rule files passed with wording and slot samples. The command-map and whitespace checks passed.
- This localized readback simplification uses the existing response contract and adds no simulator API calls, permissions or dependencies. The offline checks cover the change. No roadmap milestone applies.

Next action is integration into `main`.
