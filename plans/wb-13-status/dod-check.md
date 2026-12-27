# WB-13 definition of done

- **Role** DoD
- **Tested revision** `3fe93fdb` against `abf2e6aa`.
- **Verdict** PASSED.

Verified the shipped `status` speech rule, generated pronunciation, addressed radio dispatch and per-wingman reply scheduling. Reports use fresh, mission-matched aircraft telemetry captured at receipt. Synthetic Lua and HTTP tests cover remaining weapon counts, external fuel, overall damage inputs, empty and unavailable fields, and legacy packet compatibility. Radio tests cover distinct flight replies, individual addressing and read-only behavior. Implementation and risk reviews approve the runtime and pronunciation revisions. The plan has no open user decisions.

Independent full pytest runs passed, including slow cases.

| Subproject | Result |
| --- | --- |
| Aircraft layer | 2316 passed, 6 skipped, 12 expected failures |
| Body layer | 5077 passed, 4 expected failures |
| Audio adapter | 1119 passed, 2 skipped |

Ruff formatting and linting, mypy, generated tuning, Lua 5.1 syntax for the changed files and embedded census and telemetry chunks, and diff whitespace checks passed. Roadmap ID and link validation passed using the existing gate with its link search reading the entire input stream. The unmodified gate can misreport dangling links on both main and the feature under Bash pipefail when grep closes the pipe early.

Live aircraft-specific readings and speech timing remain unmeasured. No live acceptance check was agreed.

**Next action** Integrate the tested runtime, close the WB-13 roadmap item, and refresh the command map on main.
