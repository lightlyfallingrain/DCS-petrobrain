# AA-B4 — Anchor a verb on its position in the sentence, not on the word alone

- [x] **AA-B4 — Make a verb anchor on sentence position, so `attack`/`attack-run` could become
  `engage` synonyms without widening the set of ordinary sentences that anchor — REJECTED
  2026-12-21 (user), not built.** #status/done User, re-examining its purpose: *"An earlier
  finding was that "attack" is easily confused in whisper, that is why "engage" is the key word.
  Keep "engage". No action for "attack"."*

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

- **The anchoring half has no observable left.** Free speech to Petrovich needs the wake word,
  and an unaddressed sentence that matches nothing goes to the BL-B174 brain pick or "say again"
  whether it anchors or not (`plans/bl-b174-brain-template-pick/plan.md` C1). Measured on
  `experiment/codex` `52d8007f`: adding `attack` patterns to the `engage` rule left "the tanks are
  on the ridge", "tanks at ten o'clock" and "a track on the left" routing exactly as before.
- `feature/aa-b4-verb-anchor` (`fbe195e4`) is not merged: it tightened legacy slotted branches
  that BL-17 batch 4 has since replaced with rules.
- Near-miss verbs found while re-examining it are `[[BL-17]]` recognition expectations
  (`plans/speech-rules/plan.md`); target sub-class words are `[[BL-B179]]`.
