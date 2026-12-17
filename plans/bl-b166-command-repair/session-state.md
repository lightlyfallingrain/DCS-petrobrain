# bl-b166-command-repair — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b166-command-repair`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; nothing here touches real hardware.

Branch: `feature/bl-b166-command-repair` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b166-command-repair` · tip: see `git log -1` (commit that adds this file) · base `main` at `2a8a4178`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | done 2026-12-17, all U answered | alignment.md (goal check + plan check), plan.md |
| 2 Implement/Debug + review | done 2026-12-17: Stages 0-3 built, review APPROVED after 2 rounds (self-review) | implementation.md, review.md |
| 3 Perf + security | done 2026-12-17: perf APPROVED-MONITOR, security APPROVED; L1 low-risk awaits user | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
User's answer on security L1 (accept, or one-line cap on numeral length in `resolve_digit_word` →
Implementer → Reviewer). Then segment 4: DoD (`fast-tests.sh --full` both subprojects, dod-check.md,
BL-B166 roadmap entry, test card, delete this file) → `/merge`.

## User decisions this session
- Goal check Q1–Q5 answered before this session's architect pass (in `alignment.md`).
- U1 yes + Amendment 1 (digits fuzzy-resolved per word where a digit is expected — sound-alike
  table + char-ratio ≥ 0.8 with margin; new Stage 0). U3 yes. U4 yes, "disregard"/"never mind"
  also drop only the hold. All recorded verbatim in `plan.md`.

## Open questions for the user
- None. U2 = 2 asks max; fuzzy digits everywhere a digit is expected; long-command matching is
  generic, not mark-specific (all verbatim in `plan.md`).
- Diagram review artifact: https://claude.ai/artifact/XkpS59JZao1FoCtsMbCmgA (throwaway).

## Things a resuming session would otherwise get wrong
- **IRSA letters and `mark|waypoint` are `WordSetElement`s (fuzzy), not `SlotElement`s.** "Value
  element" in the plan means both. `set_mark_snail` has only one `SlotElement` (digits).
- `_consume_heading` splices `words` in place — any aligner must copy per attempt.
- Bare "cancel" resolves to `cancel_task` (`vocabulary.py`), "disregard"/"never mind" to
  `cancel_nevermind`.
- The adapter stays stateless by design: it emits `partial` and `continuations` for every
  transcript with no exact match; body-layer holds the dialogue state.
- Plan aligner and architect were both performed by the main loop: self-review.
- Stage 0-2 discoveries: `_DIGIT_WORD_HOMOPHONES` existed already (now an alias of
  `vocabulary.DIGIT_SOUND_ALIKES`); a digit fuzzed into IRSA "mike" at 0.5 (fixed in
  `_resolve_word_set`); repairs need `REPAIR_WORD_FLOOR` 0.75 ("bearing" fuzzed to IRSA "tango").
  A free sentence opening with a short command word ("altitude is fine") now yields a partial
  → "Say again altitude." instead of falling through — note for the review/user.
