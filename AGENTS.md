# Agent workflow

Read CLAUDE.md and .codex/workflow.md first. Ignore recursive @AGENTS.md imports.

## Responsibilities

Full behavioural work follows Explore (orchestrator and user) → Goal Aligner → Architect (Investigator as needed) → Implementer ↔ Reviewer → Performance & Security → DoD.

- Explore establishes purpose and outcomes. Goal Aligner challenges goals and reassesses consequential or changed designs.
- Architect chooses the simplest sufficient design. Investigator resolves factual uncertainty.
- Implementer verifies integration. Reviewer independently checks correctness, scope and tests. Performance & Security assesses each completed batch.
- DoD independently verifies accepted decisions, resolved findings, required checks and readiness at the tested revision. Debugger reproduces and isolates defects.

In Codex, use the light workflow in .codex/workflow.md for eligible routine work. Skip irrelevant roles for other routine work. Retain necessary independent verification. Implement testing-only aids directly with checks and no report ceremony.

## Execution

- Auto-advance agreed stages. Route fixes through implementation and independent review. Escalate unresolved behavioural, architecture, dependency, scope and risk decisions. Decide reversible details autonomously.
- Obtain user review of complex diagrams. Distinguish inferred expectations from accepted requirements.
- Create feature branches from main in worktrees. Leave the user's root untouched except for explicitly permitted clean merges. Verify existing branch status. Use one feature per worktree.
- Specify inputs and expected HEAD in briefs. Verify HEAD and stop if alignment is unsafe. Commit outputs, report SHA and harvest before removing worktrees. Never force-delete unharvested work.
- Integrate into main after DoD approval. Stop on dirty roots, conflicts or failed checks. Close merged scope. Batch flight feedback. Require live checks only by explicit agreement.

## Handoffs

Save every verdict immediately in the assigned `plans/<task>/` role file (see `plans/README.md`). Give role, revision, verdict, evidence, decisions and next action. Run `git add -- <file>` and verify with `git show :<file>` before reporting or continuing. Include the path. On failure, stop and report.

The orchestrator assigns paths and verifies verdicts before advancing. Commit verdicts before replacing them. On resumption, check the assigned worktree's staged and committed verdicts.

## Roadmap and backlog authoring

- Use plain IDs in prose and relative Markdown links in indexes, such as `[AA-1.6](AA-1.6.md)`.
- Use the entry checkbox for status. Omit Obsidian wikilinks and inline tags in new or revised text. Use prose for any additional context.
- Preserve existing links and tags outside the text being revised. This supersedes the Obsidian authoring rules in `docs/DOC_CONVENTIONS.md` and `docs/TAGS.md`.
