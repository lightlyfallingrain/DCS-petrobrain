# bl-b168-target-selection — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b168-target-selection`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units.

Branch: `feature/bl-b168-target-selection` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b168-target-selection` · tip: `git log -1` · base `main` at `fac4ffcc`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | in progress: goal check done (CONCERNS), waiting on user Q1–Q5 | alignment.md |
| 2 Implement/Debug + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Record the user's answers to Q1–Q5 under the goal check in `alignment.md` (verbatim), update the
goal-aligner memory `bl-b168-target-selection-goal-2026-12-17.md`, then Architect → `plan.md`.

## User decisions this session
- Started BL-B168 on the user's "yes" (2026-12-17), after BL-B166 merged (`29058851`).

## Open questions for the user
- Q1–Q5 in `alignment.md` (nearest group vs unit; range tie; ask vs select on a mis-heard where;
  how far from a mark; nearest-member fallback).

## Things a resuming session would otherwise get wrong
- Target selection is the **legacy** token `select_target` (`command_matcher._parse_select_slots`,
  five slots + referent), not a Lua rule — BL-B166's hold/partial machinery does not reach it, and
  `select_target` is in `voice_repair.NEVER_GUESS_TOKENS`.
- Today's winner rule: `_resolve_attack_target` — watched first, then the closest *unit*.
- "Most dangerous" precedent: `speech.py` group readout — widest `belief.threat.envelope_for`
  envelope leads (*"Danger, {type}"*). Belief-only (no omniscience).
- Descriptor table has `aaa`, the user says "triple A".
