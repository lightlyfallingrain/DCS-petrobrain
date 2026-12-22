# AA-B11 — Sound comparison replaces similar-word lists

- [ ] **AA-B11 — Heard words meet expected words through one computed sound comparison, tolerant of a foreign accent.** #status/open

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

**Why:** whisper's mishearings are open-ended, so no fixed list of similar words can keep up with
them. User (2026-12-21): *"we cannot possibly list all transmutations of misheard digits. A table is
not a long term solution. Any fixed list is not a long term solution. Same goes for everything, we
cannot rely on fixed lists of similar words."*

**Accent:** *"Important aspect there is allowance for non-native english speakers, like I am, which
makes the kinda-correct-pronunciation-but-with-foreign-accent very relevant."* Whisper turns
accented speech into wrong-but-near English words, for example "vest" for "west". The comparison
has to tolerate the usual substitutions of a non-native speaker: v/w, th/t/d/s/z, voiced versus
unvoiced consonants, vowel quality, and dropped or added final sounds. It must do this without
learning from one speaker's list.

**Bench cases the user ruled on** (BL-17 stage 5 + BL-B131, `bl17-stage3c` + `raw`):

| Said | Whisper heard | Verdict |
|---|---|---|
| scan west | "Scan vest" (now acts as scan east) | must match west |
| speed two two zero | "speed two two show" | ~220: "show" is near "zero" in a number |
| scan bearing two seven zero | "scan bearing through seven zero" | "through" ≈ "two" in a number |
| disregard | "This record." | phonetically close, should match |
| scan southeast | "scans out east" | leave |
| speed max / repeat that / watch nearest | "speed" / "do you read that?" / "What is nearest?" | leave: rare, or "say again"/"follow" are the user's words |

**Shape (proposal, design to confirm):**
- spelling → sound by general English rules, never per-word entries;
- a sound distance where near sounds cost little, with accent substitutions cheap;
- matching that ignores word boundaries ("this record" ~ "disregard");
- the position decides the candidates (digit words in a number slot, installed rule words in a
  command position); the best must clear a floor and beat the runner-up, and a tie asks.

**Replaces (debt):** `DIGIT_SOUND_ALIKES` / `_DIGIT_WORD_HOMOPHONES`, `IRSA_SOUND_ALIKES`,
`_HOUR_SPOKEN`, `_DIGIT_SPOKEN`, `_DIGIT_SPOKEN_KEYS`, `_SOUND_REWRITES`, `_BARE_WORD_ALIASES`,
`_OCLOCK_VARIANTS`, `_COMPASS_JOINS`, and the partial `sound_key` / `consonant_skeleton`.
`DESCRIPTOR_SPOKEN_FORMS` (alternative names, not mishearings) stays.

**Keep:** the user's near-miss bar. These act: candle task → cancel task, stop what → stop task.
These do not: trucks two o'clock, be careful, silence is golden. tank/range/change ask: by sound they
are nearer target/launch/cancel than scan (user, 2026-12-22). Related:
[[AA-B9]].

Plan, decisions and result: `plans/aa-b11-sound-comparison/plan.md`.

**Verify:** `tools/phrase_bench.py` on `bl17-stage3c` and `raw`; the table above as tests; zero
new WRONG.
