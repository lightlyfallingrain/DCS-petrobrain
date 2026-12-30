# Petrobrain in Codex

Run `./.codex/start` from the linked main integration checkout. Codex CLI 0.179.0 skipped project hooks in linked worktrees during testing. The launcher links the integration checkout's nine hooks and eight roles into a dedicated ~/.codex-petrobrain home. Sign in there if prompted. Reserve this home for this checkout. Launch from here even when assigning a feature worktree. In a standalone clone use ordinary `codex` to avoid duplicate hooks. Trust the project after inspection and review the repository hooks in /hooks. Use Git, Bash, jq and Python 3.

## Orchestration

- Only the parent orchestrates. For full behavioural work explicitly spawn separate subagents in AGENTS.md order. Use the matching .codex/agents role. If named roles are unavailable, give a generic subagent the matching .claude/agents/<role>.md body and explicitly select the model from the matching .codex/agents/<role>.toml. If independent delegation is unavailable, flag the blocked review.
- Use $new-feature from main. Choose unique feature/codex-<name> branches. Use $merge only after DoD. Keep feature edits in their own worktrees. Get explicit permission before publishing.
- Assign the feature worktree explicitly. Codex agents may share a checkout. Treat verdict staging as a write even for review roles. Give parallel agents separate worktrees. Serialize writers, commit each handoff and pass the new SHA. Run independent reviews against a stable tip. Use separate worktrees for concurrent writes and harvest commits before cleanup.
- Every brief includes the single-player DCS World flight-simulation video game context, no real hardware, absolute worktree, expected HEAD, agreed goal, inputs, scope and output. Verify reported commits. Read applicable subproject CLAUDE.md files even when launched at the repository root.
- Capture flight feedback in docs/acceptance before dispatch. Use $skill-name for shared skills, including references written as /skill-name. Translate Claude tool names to available Codex tools. Use repository-relative paths from the assigned worktree.

## Light workflow

Use this path directly for small, bounded changes with clear expected behaviour and a low-risk diff. Examples include documentation and diagnostics, local tooling, and isolated fixes with focused regression coverage. Decide from the affected behaviour and call paths. Use the full workflow for changes to flight models, flight controls or simulated aircraft effectors, shared contracts, security boundaries, concurrency or lifecycle invariants with broad effects, and changes with unresolved behaviour or risk. Reassess if the diff grows or the checks reveal a wider impact.

1. State the expected outcome and why the change qualifies. Implement directly in a feature worktree from main. Capture sortie feedback when applicable.
2. Run the existing changed-file checks for affected subprojects with `.claude/scripts/subproject-checks.sh <subproject> --verify`. These include format, lint, types, test collection and affected tests without slow scenarios. For changes outside those subprojects, validate the changed files and exercise the relevant entry points. Confirm the regression is covered.
3. Commit the change. Brief one independent DoD agent in light mode with the exact revision, acceptance criteria, risk boundaries and checks. The agent reviews scope, correctness, performance and security and independently verifies relevant checks. Record one verdict in `plans/<task>/dod-check.md` using the AGENTS.md handoff rules. This verdict covers review and completion. Light mode takes the place of separate role reports and the full-suite requirement in the shared DoD skill. Use the full workflow if the independent review finds wider risk. Resolve findings and reverify before merging.
4. Use $merge after approval. If integration changes the tested code or config, reassess eligibility and repeat the affected checks at the appropriate level. Keep the clean-checkout, conflict and publishing rules.

## Guardrails

Prompt and shell hooks reuse Claude scripts. Inspect /hooks before relying on them. Claude Agent, Workflow and Edit/Write hooks and permission settings are not automatically enforced. Check briefs, feedback capture, memory paths and skill layout manually, including after patch edits. Respect .claude/settings.json deny rules. Run the required checks even when hooks are unavailable.

## Smoke test

Ask Codex to spawn investigator and reviewer independently at the current SHA in separate worktrees, writing only their verdict files, and report the integration branch, one project invariant and the first step of $new-feature. Expect two reports naming main and matching HEAD. Compare equivalent tasks from the same project revision with the same acceptance criteria, recording elapsed time, interventions, findings and checks.
