# OpenCode setup (lightweight)

A two-agent OpenCode setup for Petrobrain, complementary to the Claude Code
setup in `.claude/`. Claude Code keeps planning/architecture/complex work.
OpenCode implements approved plans and reviews the result. The user
orchestrates between the two.

## Files

| File | Purpose |
|---|---|
| `opencode.jsonc` | Default agent, shared instructions, baseline permissions |
| `instructions.md` | Distilled project invariants + stop-and-ask + branch rules (supersedes Claude workflow where they conflict) |
| `agents/implementer.md` | Executes a named plan/stage, runs checks, commits on its branch |
| `agents/reviewer.md` | Read-only review vs plan; verdict APPROVE / CHANGES / BLOCKED |
| `commands/implement.md` | `/implement <plan-path> [stage] <branch>` |
| `commands/review.md` | `/review <plan-path> <base-ref>` |

No model is pinned in config or agent files: agents inherit the session
model, so local (`ollama/inkling-2-mini:latest`) and cloud models both work —
select the model in OpenCode per session. To pin one anyway, add e.g.
`"model": "ollama/inkling-2-mini:latest"` to `opencode.jsonc`.

## Typical flow

1. Claude Code produces/approves `plans/<feature>/plan.md`. You create or
   name the feature branch.
2. In OpenCode (implementer is the default agent):
   `/implement plans/<feature>/plan.md <stage> <branch>`
   The implementer verifies branch/HEAD/tree, implements only that stage,
   runs the subproject's checks, commits locally, and reports. On any
   contradiction or open question it stops and asks you — it does not
   improvise a design.
3. `/review plans/<feature>/plan.md <base-ref>`
   Verdict plus severity-ordered findings. You decide next steps (fix round
   via implementer, or hand a question back to Claude Code).
4. Push/merge and Definition-of-Done remain outside OpenCode: the
   implementer never pushes or merges; reviewer never edits.

## Guardrails

- Permissions deny reviewer edits, implementer subagent launches, pushes,
  merges/rebases/stashes, and edits under `.claude/` or `.opencode/`.
- No hooks, plugins, MCP servers, skills, or scripts — deliberately, to stay
  light enough for a small local model. Project facts live in
  `instructions.md`; per-subproject commands are read from each subproject's
  `CLAUDE.md` at task time so they cannot go stale here.
