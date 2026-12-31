# Wingbrain Lua state definition of done

**PASSED** in Codex light mode at `df69aee40100e8a4636b52b8ee9fef8932384504`.

- The existing Wingbrain manager queues `wingman-start` at creation. Its scoped dispatch initializes separate Lua records by flight number using `number` and the existing spoken `Number N` label as `callsign`.
- An offline probe drove the actual manager, scoped radio dispatcher and shipped Lua rules. It confirmed distinct records at startup, removal of only the lost wingman's record, preservation of the loss report with and without a record, and fresh records after restart.
- All 98 focused lifecycle, radio and zigzag tests passed. The rule checker passed for all 14 files with wording and sample slots enabled. The command-map check and diff whitespace check passed.
- The bounded Lua table uses existing simulator events and introduces no permissions, new runtime dependencies or controller changes. The documentation diff updates the command-map stamp. No roadmap milestone or live simulator check was required.

Next action is integration into `main` after the orchestrator verifies the required subproject checks.
