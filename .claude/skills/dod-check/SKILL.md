---
name: dod-check
description: Independently verify completion against the exact feature revision.
---

Use the DoD role contract. Check actual branch SHA and derive affected subprojects from the diff against the integration baseline.

- Check full requirements coverage, using `.claude/scripts/accepted-items-ledger.sh plans/<feature>` where applicable.
- Verify review.md and risk-review.md are approved and required findings resolved; do not treat reports as proof of tests.
- Run each affected subproject's format, lint and type checks in its own venv; run `fast-tests.sh --full <subproject>`. Include applicable JS/Lua checks.
- Verify actual code path integration, clean committed state, roadmap updates and any explicitly agreed live acceptance. Routine flight feedback is not a completion gate.
- Record PASSED/FAILED, tested revision, results, blockers and pending in-game tests in dod-check.md.

Do not merge or claim unrun checks passed.
