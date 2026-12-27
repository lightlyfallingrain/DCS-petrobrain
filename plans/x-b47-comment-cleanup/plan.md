# X-B47 — Source comment cleanup

Workflow: non-agentic (user-requested); verdicts are self-review. Independent DoD or user approval before integration.

## Goal

Comments and docstrings state current truth only. History stays in Git.

## Scope

- Remove: decision chronicles, dated amendments, origin stories ("added after…", "was…", "previously…"), ticket IDs that only record where something came from, comments restating the code.
- Keep: non-obvious contracts, invariants, units, rationale, evidence sources (file, measurement, DCS behaviour), API/CLI docstrings, tool directives (`noqa`, `type: ignore`, shebangs, `luacheck`), licences.
- Files: tracked `src/`, `tests/`, `tools/`, Lua, `run-scripts/`, `.claude/` scripts and hooks.
- Non-scope: `research/` and `docs/` (dated evidence by design), Markdown, behaviour, identifiers, string literals that are not docstrings.

## Decisions (self, reversible)

- D1 Ticket IDs: keep only where the ID points at an open item explaining a current limitation; drop origin-only IDs.
- D2 Dates: drop, unless the date qualifies evidence (e.g. DCS version observed).
- D3 Rationale that needs history to make sense is rewritten as present-tense rationale, not deleted.
- D4 Tuning docstrings feed generated defaults: regenerate and diff when touched.
- D5 Probe scripts (`Export.probe-*`, `*-probe-hook.lua`) are recon evidence: keep their dated findings and rationale; fix only references to files that no longer exist.
- D6 Test docstrings keep plan test letters, section numbers and recorded digests/measurements (they trace a test to its requirement); fix only stale wording (e.g. "today's law", a removed law).
- D8 (user, supersedes D1's and D6's keep-rules for plan refs) Remove references to archived plans and historical decision IDs (plan D-/U-numbers, milestone/stage labels) unless needed to understand a current constraint; state the constraint itself. Research/evidence documents and current docs stay referenced. Applied from world-model onward; earlier subprojects need a follow-up pass.
- D7 Docstrings and argparse strings shown as `--help` are corrected when stale (user-approved); the equivalence check then reports only those string changes.
- D9 One-off measurement/validation tools named after a milestone stage (e.g. `measure_m7_stage4_perf.py`) are evidence like D5: keep stage labels that identify the run, its research note or run-instructions section; replace archived plan paths with the requirement they quoted. Runtime strings (skip reasons, stored notes) stay unchanged.

## Stages

One commit per subproject: dcs-coords, launcher, brain-layer, run-scripts, raster-chart-viewer, world-model, mission-interpreter, audio-adapter, aircraft-layer, body-layer, .claude.

## Status

- Done: dcs-coords, launcher, aircraft-layer, brain-layer, audio-adapter, world-model, mission-interpreter, raster-chart-viewer, body-layer (src, tools, tests; full suite 4620 passed, 4 xfailed; zero code changes vs baseline).
- Done: `.claude` scripts and skill scripts (shell: comment-stripped lines equal + `bash -n`; Python: AST equal).
- Open: run-scripts; D8 follow-up pass for dcs-coords, launcher, aircraft-layer, brain-layer, audio-adapter.
- Left by rule (runtime strings with plan/ID text): body-layer argparse help, generated-file headers (`generate_defaults.py`, `render_triggers.py`), log/assert/xfail-reason strings.

## Verification

- Per file: Python AST equal with docstrings removed; Lua `luac -s` bytecode equal; shell diffs read by hand.
- Per subproject: `.claude/scripts/subproject-checks.sh <sub>`; full suites at end.
- Self-review of each diff for lost contracts.
