# bl-b166-command-repair — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b166-command-repair`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b166-command-repair` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b166-command-repair` · tip: see `git log -1` (commit that adds this file) · base `main` at `2a8a4178`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done, waiting on user (U1–U4, diagram review) | alignment.md (goal check + plan check), plan.md |
| 2 Implement/Debug + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Record the user's answers to U1–U4 in `plan.md` ("Decisions Requiring User Input", an
`**Answered <date> (user, verbatim):**` line) and amend the plan if any differs from the
recommendation; then segment 2: Implementer role, Stage 1 (audio-adapter aligner), per `plan.md`.

## User decisions this session
- Goal check Q1–Q5 answered before this session's architect pass (in `alignment.md`).
- U1–U4: pending.

## Open questions for the user
- U1 likely-template acts like exact (rec. yes) · U2 re-ask cap 3 · U3 holdable = ≥ 3 values, derived · U4 bare "cancel" in a hold drops only the hold.
- Diagram review: the plan's "Design Overview (diagrams)" were published as a throwaway artifact.

## Things a resuming session would otherwise get wrong
- **IRSA letters and `mark|waypoint` are `WordSetElement`s (fuzzy), not `SlotElement`s.** "Value
  element" in the plan means both. `set_mark_snail` has only one `SlotElement` (digits).
- `_consume_heading` splices `words` in place — any aligner must copy per attempt.
- Bare "cancel" resolves to `cancel_task` (`vocabulary.py`), "disregard"/"never mind" to
  `cancel_nevermind`.
- The adapter stays stateless by design: it emits `partial` and `continuations` for every
  transcript with no exact match; body-layer holds the dialogue state.
- Plan aligner and architect were both performed by the main loop: self-review.
