---
name: non-agentic-workflow
description: Run the role sequence for one feature or fix with no subagents — the main loop performs each role from its agent file, in four segments, stopping at each boundary with a summary and the state on disk
type: user-invocable
---

Run this project's role sequence **without the Agent tool**: the main loop reads each role's file in
`.claude/agents/` and performs that role itself. Usage: `/non-agentic-workflow <feature or task>`,
or `/non-agentic-workflow resume <feature>` in a new session.

Added 2026-12-15 by user direction. The user's specification, in their words:

> *"when invoked, for the duration of current session, do not use agents or spawn sub-agents. do the
> workflow steps as orchestrator — read the agent file to understand the role and perform it — do
> workflow in following segments, stop at segment boundary. Provide user a summary of what was done
> and ask how to proceed. Write all important information on disk so that a new session can
> continue without current context."*

## The one hard rule

**From invocation to the end of the session: no `Agent`, no `Workflow`, no `SendMessage` to a
subagent, no skill that spawns agents** (`/retro`, `/integrity-audit`, `/code-review` above `low`,
`/security-review`, `anthropic-skills:deep-research` — read a skill before running it during this
mode, and skip or hand-do any step that dispatches). If a step seems to need an agent, do the work
inline, or stop and ask. This survives compaction and `/clear` only through `session-state.md`'s
`Mode:` line — a resumed session re-invokes this skill.

## Everything that changes, and what does not

| Normal sequence | Under this skill |
|---|---|
| Role runs as subagent, model from its frontmatter | Main loop performs it on the **session's** model. If a role's file declares a stronger model than the session's (goal-aligner is `opus`), say so once at the segment start. |
| Read-mostly roles in `isolation: "worktree"`, then `/harvest-agent-commit` | **All roles work in the feature's own worktree**; reports commit straight onto the feature branch. Nothing to harvest. |
| Auto-Advance through the whole sequence | Auto-advance **inside** a segment only; **stop at every segment boundary**. |
| `graph-query-reminder.sh` fires at architect/debugger/investigator dispatch | No dispatch, so no hook: **run `.claude/scripts/gq.sh` and `python3 .claude/scripts/memory-search.py` yourself** before performing those roles (root `CLAUDE.md`, "Knowledge graph"). |
| Agent prompt opens with the video-game line | No prompts to write; any *external* request still says it. |
| Roles write `.claude/agent-memory/<role>/` | **Still do** — when performing a role, follow its memory section; a lesson the role learned is the most valuable output and costs one file. |

Unchanged: feature worktree from local `main` (`/new-feature`), the repo root is the user's, report
file names each role's own file names (`plan.md`, `alignment.md`, `implementation.md`, `review.md`,
`performance.md`, `security.md`, `dod-check.md`…), escalation rules, flight-feedback
capture-then-explore, the perf/sec cadence (once per batch), DoD PASSED → `/merge`. Inside a
worktree use `Write`/`Edit`, not heredocs or `>>`.

## Performing a role

1. **Read the role's file in full** — `.claude/agents/<role>.md` — every time, not from memory of an
   earlier session; role files change.
2. **Take its inputs as the dispatch prompt would have named them**: branch, expected tip sha
   (`git rev-parse HEAD` in the worktree), the plan and reports it reads.
3. **Do its steps and write its output file**, in its format, at the path it names.
4. **Change hats deliberately.** Self-review is the weak point of this mode: the Reviewer, Security
   and Performance roles lose the independent read a fresh agent gives. Mitigate, do not pretend
   otherwise: perform them from the **diff and the plan as written** (`/extract-feature-diff`, the
   files on disk), not from what you remember intending; walk the role's checklist item by item;
   and in the segment summary say plainly where the review is self-review.
5. **Commit the role's output** on the feature branch before moving to the next role.

## The four segments

Each ends with: update `session-state.md` → commit → **summary to the user and ask how to proceed.**
Stop there; do not start the next segment on assumption.

### Segment 1 — Goal align, architecture & investigation, plan align

- If consequential and not yet explored: **`/explore` with the user first** (`AGENTS.md`, "Explore
  Before Deciding") — this mode makes it easier, not optional.
- **Goal Aligner** → `alignment.md` (skip for no behavioural content, and say so).
- **Architect** → `plan.md`, decisions numbered `U<n>`; **Investigator** inline wherever the
  architect file says to invoke it → `<module>/research/<date>-<slug>.md`.
- Complex feature: publish the plan's diagrams as a throwaway artifact for review (`AGENTS.md`,
  "Diagram review after Architect").
- **Plan Aligner** → appends to `alignment.md`.
- Boundary summary: the plan in a few lines (a diagram if it replaces prose), open `U<n>` questions
  with a recommendation each, CONCERNS/MISALIGNED from alignment.

**Bug fix:** segment 1 shrinks to investigation (graph/memory search, Investigator if DCS internals
are unknown); the **Debugger** role runs in segment 2. Refactor: Architect only.

### Segment 2 — Implement or debug, with the review loop

- **Implementer** (per plan stage) or **Debugger** (reproduce → isolate → fix → verify) →
  `implementation.md` / `debug.md`; run the touched subprojects' checks
  (`.claude/scripts/fast-tests.sh <subproject>`).
- **Reviewer** → `review.md`. Required fixes → Implementer → Reviewer again, **inside the segment**,
  until APPROVED.
- Scope: the stages the user picked at the previous boundary; default all unblocked stages. A stage
  needing a flight or the user's judgement ends the segment early — say so.
- Boundary summary: what was built, the review verdict, anything carried as `#needs-flight`.

### Segment 3 — Performance and security

- **Performance Reviewer** → `performance.md`; **Security** (deep analysis, its Mode 2) →
  `security.md`. Once for the batch built in segment 2.
- A change request from either **re-enters the segment 2 loop** (Implementer → Reviewer of the fix,
  `AGENTS.md`), done inside this segment, then the requesting review is re-checked.
- Boundary summary: findings, what changed in response, anything deferred and to which entry.

### Segment 4 — Definition of Done and merge

- **DoD** → `dod-check.md`: full suite (`fast-tests.sh --full`), checklist, notes harvest, roadmap
  entry (with the "does this change the next milestone" line), test card if a flight is owed.
- **Delete `session-state.md`** in the DoD commit — it is transient; the role reports are the record.
- DoD PASSED → **`/merge`** without asking (root `CLAUDE.md`, "Workflow"); not passed → stop.
- Final summary: merged or not, what the user must fly and on which branch (`main` after merge).

## `plans/<feature>/session-state.md` — the resume point

Precedent: `plans/classification-refinement/session-state.md`. Rewrite it (not append) at every
boundary and whenever the user answers something; commit it. A new session must be able to resume
from it **plus the files it names**, and nothing else:

```markdown
# <feature> — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume <feature>`)

Branch: `<branch>` · worktree `<path>` · tip `<sha>` · base `main` at `<sha>`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done / in progress / not started | alignment.md, plan.md, research/… |
| 2 Implement/Debug + review | … | implementation.md, review.md |
| 3 Perf + security | … | performance.md, security.md |
| 4 DoD + merge | … | dod-check.md |

## Next action
<one exact step: role, stage, file>

## User decisions this session
<U<n> — answer, in the user's words where the wording carries the reasoning, and date>

## Open questions for the user
## Things a resuming session would otherwise get wrong
<what was tried and rejected, a measurement, a trap — anything not in the role reports>
```

**Resume:** read `session-state.md`, then every file it names, `git -C <worktree> log --oneline
main..HEAD`, check the tip matches; mismatch → report it before anything else. Then continue from
"Next action" under the same hard rule.
