# BR-2 — alignment (self-review, 2026-12-22)

**Verdict:** ALIGNED, pending the user's review of the plan's design diagram.
The full 2026-10-31 and 2026-11-16 goal checks are in git (commit `3748fff2` on this branch).

## Why

The pilot talks to Petrovich as to a front-seater. A question that crosses sources gets one short answer he can
act on: what is ahead, where the air defences are, what lies between us and the target. A complex instruction is
carried out through the same rule his voice runs.

## Expectations (current)

- E1 The phrasebook is untouched: same action, readback and timing.
- E2 Heard speech is never met with silence: do, ask "which one", or "Unable, <reason>".
- E3 A brain command has the voice path's exact effect: same Lua rule, readback, task, marker, cancel.
- E10 A cross-source question gets one direct answer, not a tool dump.
- E11 Positions are clock + km as of speaking. A waypoint is heading + km. No `OP_*`, no seconds, no decimals.
- E12 Each item says how he knows: seen, "seen earlier", or briefed, not seen.
- E13 A side word only from IFF or the brief page; the model never infers a side.
- E14 At most 4 items, most dangerous first by code, "and N more"; "nothing" when nothing.
- E15 The route-leg scan uses the phrasebook scan, then reports as found.
- E16 "Stand by", then the answer. Danger cuts in; the remainder is finished when free, re-rendered.
- E17 Unknown → says so. Never invents a unit, place or number.
- E18 Phrasebook questions asked through the brain give the phrasebook's content.
- E19 Only when asked; never how to fly or when to fire.

## Concerns resolved by the plan

- D7 shape (Finding 1) → D8 refs rendered in place.
- Briefed source (Finding 2) → brief page only.
- Provenance dropped by the model (Finding 3) → part of the ref rendering.
- Friend/foe (Finding 4) → IFF verdicts only.
- Omission (Finding 6) → D9.
- Route scan (Finding 7) → D13.
- Wording drift in commands → D1 (rule id + params).

## Open

None. The user's review of the design diagram is pending.
