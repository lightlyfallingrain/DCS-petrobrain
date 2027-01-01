# Wingbrain Lua state reuse definition of done

**PASSED** in Codex light mode at `5ab88fb17f1149122003346002e35b27a36625e1`.

- The zigzag sequence keeps its progress in the flight-number record. Start registration preserves an active sequence if another Lua file starts it first. Live telemetry, generation checks, commands and timing still use the existing paths. Radio rules keep using the runtime's recipient scope.
- Independently ran 99 lifecycle, radio and zigzag tests, including both start-handler orders. All 14 Lua files passed with wording and slot samples. The command-map and whitespace checks passed.
- An offline probe drove the actual manager and Lua dispatcher. A manager-emitted loss cleared only the lost wingman's state, and only the survivor issued its pending leg. The supported roster feed preserves the original flight numbers, and the manager excludes actors recorded as lost for the mission.
- This refactor keeps one bounded progress record per actor and uses existing permissions and interfaces. No roadmap milestone or live simulator check applies.

Next action is integration into `main` after the orchestrator verifies the subproject checks.
