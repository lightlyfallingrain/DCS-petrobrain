# Agent workflow

Read CLAUDE.md and .codex/workflow.md first. Ignore recursive @AGENTS.md imports.

## Responsibilities

Full behavioural work follows Explore (orchestrator and user) → Goal Aligner → Architect (Investigator as needed) → Implementer ↔ Reviewer → Performance & Security → DoD.

- Explore establishes purpose and outcomes. Goal Aligner challenges goals and reassesses consequential or changed designs.
- Architect chooses the simplest sufficient design. Investigator resolves factual uncertainty. Debugger reproduces and isolates defects.
- Implementer verifies integration. Reviewer independently checks correctness, scope and tests. Performance & Security assesses each completed batch.
- DoD independently verifies accepted decisions, resolved findings, required checks and readiness at the tested revision.

For routine work, skip irrelevant roles but retain necessary independent verification; in Codex, use its light workflow when eligible. Implement testing-only aids directly with checks, without reports.

## Execution

- Auto-advance agreed stages. Route fixes through implementation and independent review. Escalate unresolved behavioural, architecture, dependency, scope and risk decisions; decide reversible details autonomously.
- Obtain user review of complex diagrams. Distinguish inferred expectations from accepted requirements.
- Create feature branches from main, one feature per worktree. Verify existing branch status. Leave the user's root untouched except explicitly permitted clean merges.
- Specify inputs and expected HEAD in briefs. Verify HEAD; stop if alignment is unsafe. Commit outputs, report SHA and harvest before removing worktrees. Never force-delete unharvested work.
- Integrate into main after DoD approval. Stop on dirty roots, conflicts or failed checks.

## Handoffs

Save every verdict immediately in its assigned `plans/<task>/` role file: role, revision, verdict, evidence, decisions, next action. Before reporting or continuing, run `git add -- <file>` and verify with `git show :<file>`; on failure, stop and report. Include the path.

The orchestrator assigns paths and verifies verdicts before advancing. Commit verdicts before replacing them; on resumption, check staged and committed ones.

## Roadmap and backlog authoring

Supersedes the Obsidian rules in `docs/DOC_CONVENTIONS.md` and `docs/TAGS.md`.

- Use plain IDs in prose, relative Markdown links in indexes: `[AA-1.6](AA-1.6.md)`.
- Show status by entry checkbox, other context in prose. No Obsidian wikilinks or inline tags in new or revised text; preserve others.
