# Petrobrain in Codex

Run `./.codex/start` from the linked experiment/codex integration checkout. Codex CLI 0.179.0 skipped project hooks in linked worktrees during testing. The launcher links the integration checkout's nine hooks and eight roles into a dedicated ~/.codex-petrobrain home. Sign in there if prompted. Reserve this home for this checkout. Launch from here even when assigning a feature worktree. In a standalone clone use ordinary `codex` to avoid duplicate hooks. Trust the project after inspection and review the repository hooks in /hooks. Use Git, Bash, jq and Python 3. Keep the chosen Codex model across roles for comparisons.

## Orchestration

- Only the parent orchestrates. For behavioural work explicitly spawn separate subagents in AGENTS.md order. Use the matching .codex/agents role. If named roles are unavailable, give a generic subagent the matching .claude/agents/<role>.md body. If independent delegation is unavailable, flag the blocked review.
- Use $new-feature from experiment/codex. Choose unique feature/codex-<name> branches. Never change main or experiment/lean-agents. Use $merge only after DoD. Get explicit permission before publishing.
- Assign the feature worktree explicitly. Codex agents may share a checkout. Treat verdict staging as a write even for review roles. Give parallel agents separate worktrees. Serialize writers, commit each handoff and pass the new SHA. Run independent reviews against a stable tip. Use separate worktrees for concurrent writes and harvest commits before cleanup.
- Every brief includes the single-player DCS World flight-simulation video game context, no real hardware, absolute worktree, expected HEAD, agreed goal, inputs, scope and output. Verify reported commits. Read applicable subproject CLAUDE.md files even when launched at the repository root.
- Capture flight feedback in docs/acceptance before dispatch. Use $skill-name for shared skills, including references written as /skill-name. Translate Claude tool names to available Codex tools. Use repository-relative paths from the assigned worktree.

## Guardrails

Prompt and shell hooks reuse Claude scripts. Inspect /hooks before relying on them. Claude Agent, Workflow and Edit/Write hooks and permission settings are not automatically enforced. Check briefs, feedback capture, memory paths and skill layout manually, including after patch edits. Respect .claude/settings.json deny rules. Run the required checks even when hooks are unavailable.

## Smoke test

Ask Codex to spawn investigator and reviewer independently at the current SHA in separate worktrees, writing only their verdict files, and report the integration branch, one project invariant and the first step of $new-feature. Expect two reports naming experiment/codex and matching HEAD. Compare equivalent tasks from the same project revision with the same acceptance criteria, recording elapsed time, interventions, findings and checks.
