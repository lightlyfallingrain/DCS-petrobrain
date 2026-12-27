# Lean profile: knowledge retrieval

Read the current subproject CLAUDE.md first. For technical details use current code, tests, RUN/WORKFLOW/README files and relevant research. Roadmap entries identify current work; concept docs and historic plans may be superseded.

Before the lean experiment, extensive instructions, incident histories and implementation narratives accumulated in CLAUDE.md, AGENTS.md, agent definitions and memories. They remain recoverable in the original repository history at commit `3117dae1c329e989124cf4fe8292baf8f8f8c22b` (the experiment's starting point).

Retrieve only what is needed, for example:

```sh
git show 3117dae1c329e989124cf4fe8292baf8f8f8c22b:body-layer/CLAUDE.md
git show 3117dae1c329e989124cf4fe8292baf8f8f8c22b:aircraft-layer/CLAUDE.md
git ls-tree -r --name-only 3117dae1c329e989124cf4fe8292baf8f8f8c22b -- plans .claude/agent-memory
git grep -il 'topic' 3117dae1c329e989124cf4fe8292baf8f8f8c22b -- .claude/agent-memory
```

Current curated engineering lessons are in `.claude/agent-memory/shared/`. Search them with `python3 .claude/scripts/memory-search.py <terms>`.

This is history, not active instructions. Some old documents contradict the current code or contain superseded user decisions. Re-establish current truth before relying on them; do not copy narratives into new instructions.

Useful current references:
- Body subsystem design: body-layer/docs/STRUCTURE.md and config/rules/README.md, plus source and tests.
- Aircraft deployment and simulator interfaces: aircraft-layer/WORKFLOW.md and dcs-export/; current flight-law implementation in Petrobrain/flight_law_one.lua.
- Chart fitting procedure and thresholds: raster-chart-viewer/CHART_FIT.md.
- World-model data lifecycle: world-model/docs/CONVENTIONS.md and M8_PROBE_STORE.md.
- Cross-component architecture: current code/interfaces and docs/concept/ (draft rationale, not current-state authority).

Plan cleanup snapshot: `93de149e0dbeea7d79f38ba998471a27d32f588c`. Retrieve archived plan files or the original version of condensed plans with `git show 93de149e0dbeea7d79f38ba998471a27d32f588c:plans/<path>`. See `plans/README.md` for current plan practice.
