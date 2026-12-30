# Rules configuration move

DoD · `29509fb21d6b08d7d8737e17eb8ee03daa34ab09` · **PASSED**

- The four Mi-24P TOML files and switch reference are grouped under `config/rules/mi-24p/`. The trigger catalog is at `config/rules/triggers.md`. The old directory has no tracked files. Parsed TOML values and the trigger catalog matched the baseline. Aircraft-layer Lua changes are comments, and shipped rule sources are unchanged.
- Startup discovery, rule validation, the reference generators, and the migration guide use the new paths. Coverage includes skipping rule-only folders and reporting an incomplete aircraft registry. In a disposable repository, staged changes to either TOML source triggered regeneration and staging at the new switch reference path.
- Light workflow fits this relocation. The extra file checks are confined to startup discovery. Rule execution, parsing boundaries, and simulator I/O follow the existing paths.

Independent changed-file checks passed with 4,478 body-layer tests, four expected failures, and 224 aircraft-layer tests. Format, lint, source types, Lua syntax, all 13 rule files, generated defaults and references, command map, Bash syntax, hook behavior, roadmap consistency and diff checks passed. BL-18, BL-B132 and BL-W19 reference the new paths. No live DCS check was agreed or performed.

Next, merge the tested change into a clean main checkout.
