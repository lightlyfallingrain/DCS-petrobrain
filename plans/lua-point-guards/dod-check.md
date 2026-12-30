# Definition of done

DoD · PASSED · `b09bfc852cc5e5a2f0c4888d1fc0dc25f958786f` with reviewed code `8439dd346eea67de92bb90cb77d26c96f48d88a0`

- E1. Both rule files import the active directory's `tools.lua`. Load and dispatch coverage verifies filename order independence, a module instance per importing file, and reload after a helper edit.
- E2. Mark and waypoint checks share the numbered refusal. Existing lookup actions, index domains, readbacks and early exits are preserved. Exported command registrations matched the tracked audio-adapter fixture byte for byte.
- E3. Imports are restricted to `tools` during file initialization. The existing instruction budget and restricted environment apply. Regression coverage confirms missing, invalid, runaway or refused helper initialization affects only the importing rule file. Normal dispatch refusals retain their behavior. Review and Performance & Security approved the tested code, and intervening commits contain only verdicts.

Independent verification passed. Body-layer format, lint and types passed. The full body-layer suite reported 5,353 passed and four expected failures. The offline Lua checker passed for 14 files in both the working tree and the index snapshot. The command map was current with 89 tokens, and the integration diff passed `git diff --check`.

The worktree was clean before recording this verdict. No roadmap entry or live flight acceptance applied. Verification was offline. Next action is integration into `main` by the orchestrator.
