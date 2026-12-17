# bl-b168-target-selection — session state / resume point

**Transient working file. Deleted at DoD.** Mode: non-agentic (`/non-agentic-workflow resume bl-b168-target-selection`)

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; targets are simulated mission units.

Branch: `feature/bl-b168-target-selection` · worktree `/Users/sg/Code/DCS-petrobrain-bl-b168-target-selection` · tip: `git log -1` · base `main` at `fac4ffcc`

| Segment | State | Outputs |
|---|---|---|
| 1 Goal/Arch/Plan align | in progress: goal check answered; plan + plan check done; waiting on user (Q6, U1–U3) | alignment.md, plan.md |
| 2 Implement/Debug + review | not started | implementation.md, review.md |
| 3 Perf + security | not started | performance.md, security-review.md |
| 4 DoD + merge | not started | dod-check.md |

## Next action
Record the user's answers to Q6 (order everywhere vs tie-break) and U1–U3 in `plan.md` /
`alignment.md`, amend the ranking section if needed, then segment 2: Implementer Stage 1.

## User decisions this session
- Started BL-B168 on the user's "yes" (2026-12-17), after BL-B166 merged (`29058851`).
- Q1–Q5 answered + "put unknown above neutral" (verbatim in `alignment.md`).

## Open questions for the user
- Q6 (alignment plan check): priority order everywhere, or nearest first + order as tie-break.
- U1 drop watched-first; U2 range tolerance ±50 %; U3 "Say again type."

## Things a resuming session would otherwise get wrong
- Target selection is the **legacy** token `select_target` (`command_matcher._parse_select_slots`,
  five slots + referent), not a Lua rule — BL-B166's hold/partial machinery does not reach it, and
  `select_target` is in `voice_repair.NEVER_GUESS_TOKENS`.
- Today's winner rule: `_resolve_attack_target` — watched first, then the closest *unit*.
- "Most dangerous" precedent: `speech.py` group readout — widest `belief.threat.envelope_for`
  envelope leads (*"Danger, {type}"*). Belief-only (no omniscience).
- Descriptor table has `aaa`, the user says "triple A".
