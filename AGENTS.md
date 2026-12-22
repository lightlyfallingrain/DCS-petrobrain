# Agent workflow

Codex must first read CLAUDE.md and .codex/workflow.md. Ignore recursive @AGENTS.md imports.

## Responsibilities

For behavioural work: Explore (orchestrator with user) → Goal Aligner → Architect (Investigator as needed) → Implementer ↔ Reviewer → Performance & Security → DoD.

- Explore: clarify purpose and expected outcomes before design.
- Goal Aligner: challenge the goal; check design alignment again when consequential or changed.
- Architect: design the simplest sufficient solution; resolve factual uncertainty through Investigator.
- Implementer: implement approved scope and verify integration.
- Reviewer: independently assess correctness, scope and tests.
- Performance & Security: assess introduced risks once per completed batch.
- DoD: independently verify accepted requirements, evidence and readiness.
- Debugger: reproduce, isolate and diagnose defects when needed.

Skip irrelevant roles for non-behavioural or routine tasks; never skip necessary independent verification. Testing-only aids: direct implementation and checks, no report ceremony.

## Execution

- Auto-advance through agreed stages. Route required fixes through implementation and independent review.
- Escalate unresolved behavioural, architectural, dependency, scope or risk decisions. Decide reversible local details autonomously.
- Obtain user review of complex design diagrams. Do not equate inferred expectations with accepted requirements.
- All work uses worktrees; leave the user's root untouched except an explicitly permitted clean merge. Create feature branches from the integration baseline.
- Agent briefs specify expected commit and inputs. Verify HEAD before work; stop if it cannot safely be aligned. Commit outputs, report SHA and harvest before removing worktrees; never force-delete unharvested work.
- One active feature per worktree. Check actual branch status before duplicating work.
- DoD must account for all accepted decisions, resolved findings and full checks against the tested revision. Report checks actually performed. Merged, DoD-complete work is closed; flight feedback is triaged in batches. Specific live checks are required only by explicit agreement.
- On the experimental profile, integrate only into its own branch; never automatically merge it into main. DoD approval permits integration. Stop on dirty roots, conflicts or failed checks.

## Handoffs

Use the smallest sufficient output: verdict, findings, evidence, decisions and next action. Every agent must save each verdict, including approvals, failures and blocked outcomes, as soon as it is reached. Record the role, assessed revision, verdict and brief supporting evidence in the assigned role file under `plans/<task>/` (see `plans/README.md`). Immediately run `git add -- <file>` and verify the saved verdict with `git show :<file>` before reporting it or starting more work. Include the path in the handoff. If saving or staging fails, report the blocker and stop the handoff.

The orchestrator assigns the path in each brief and verifies the staged or committed verdict before advancing. Commit each verdict before replacing it on a later pass so earlier decisions remain recoverable in Git. On resumption, check the assigned worktree’s index and committed files for verdicts.
