# AA-B11 — One computed sound comparison

Video game add-on context: Petrobrain is a hobby add-on for the DCS World flight-simulation video
game; Petrovich is a simulated crew member, nothing here touches real hardware.

Workflow: non-agentic, self-review only (user, 2026-12-21). Baseline `36e272fd` (`experiment/codex`).
Entry and user rulings: `audio-adapter/ROADMAP/AA-B11.md`.

## Goal

Heard words meet expected words through one sound comparison computed from general knowledge of
English sound, tolerant of a non-native accent. No list of mishearings, no per-word sound-alike.

## Today (what is replaced)

Every word comparison is spelling-based `difflib` or a crude respelling, patched by tables:

| Site | Today | Table debt |
|---|---|---|
| fixed word / word set (`rule_patterns._char_ratio`) | spelling ratio | — |
| command-word bar (`command_word_heard`) | spelling or consonant skeleton | `consonant_skeleton` |
| digit in a number slot (`resolve_digit_word`) | table, then respelling | `DIGIT_SOUND_ALIKES`, `_DIGIT_SPOKEN` |
| IRSA letter (`resolve_irsa`) | table, then respelling | `IRSA_SOUND_ALIKES` |
| clock hour (`_resolve_hour`) | skeleton | `_HOUR_SPOKEN` |
| sound phrase step + template pick | word-aligned respelling | `_SOUND_REWRITES`, `sound_key` |
| normalisation | variant tables | `_OCLOCK_VARIANTS`, `_COMPASS_JOINS`, `_BARE_WORD_ALIASES` |

## Design

```
word ──► pronunciation (phonemes) ──┐
                                    ├─► weighted alignment ──► similarity 0..1
expected words ─► pronunciation ────┘     (feature costs, boundaries ignored)

position ─► candidates (digits in a number slot, letters in a letter slot,
            rule words in a command position) ─► best ≥ floor and beats runner-up, else ask
```

- **Pronunciation:** subset of the CMU dictionary for every expected word
  (rule, slot, number, clock, word-set and filler words; `src/pronunciations.txt`, cut by
  `tools/cut_pronunciations.py`, full CMU licence in its header; a test fails when a rule word is
  missing); any other word by general letter-to-sound rules.
- **Separable package** `src/phonetics/` (stdlib only, imports nothing from the adapter; host
  supplies lexicon file, floors and margins). Adapter side: `speech_lexicon.LEXICON`,
  `pronunciation_vocabulary.expected_words`.
- **Distance:** edit alignment over phonemes; substitution cost from articulatory features
  (voicing, place, manner; vowel height/backness). Accent tolerance is feature classes, not word
  pairs: voicing flips, dental fricative ↔ alveolar stop/fricative (th/t/d/s/z), v ↔ w, vowel
  quality, a dropped or added final sound, and s ↔ sh (added in build; same class of swap) all cost
  little. Similarity = 1 − 2·cost/(len a + len b): missing sound counts ("don't know" 0.55, not
  "have controls").
- **Boundaries:** heard and expected spans are compared as phoneme strings ("this record" ~
  "disregard" 0.88; "north west" ~ "northwest"). In the sound step a stretch at `SOUND_ANCHOR_FLOOR`
  (0.85) or above counts for every word it spans, so "This record." acts as disregard (user
  2026-12-22: "this record" is no Petrobrain phrase; matching is against the template words); a
  merely near stretch counts per template word ("look at" 0.65 is not "repeat").
- **Known words are themselves:** a heard word the lexicon knows (an expected word) is picked as
  or repaired into another only on an exact sound ("for" is four; "near" is not zero, "night" not
  nine, "stop" not "step"). A
  heard word under 3 phonemes likewise needs an exact sound ("it" is not eight, "ate" is).
- **Values only where taken:** the aligner protects a word as a possible digit or letter only when
  the pattern has a slot or letter set that takes one ("line level flight": "line" is an extra word,
  though it sounds like "nine").
- **Value range:** each digit is read by sound on its own; a value out of range (bearing 370) asks,
  never falls back to a runner-up digit.
- **Names stay names:** "niner", "oh" (zero), `DESCRIPTOR_SPOKEN_FORMS` are alternative names, not
  mishearings.
- **Floors** (sound scale; unrelated words reach 0.5–0.75 by sound, so single-word floors sit
  higher than spelling ones):

  | Floor | Value | Set by |
  |---|---|---|
  | `_WORD_REPAIR_FLOOR` (rule literal/word-set repair, collision probe) | 0.75 | 0.6 rejected 10 shipped rules at load |
  | `SOUND_CREDIT_FLOOR` (sound step, per garbled stretch) | 0.65 | "stop what" acts; anchor still required, so "lift"/"repeat" 0.70 cannot act alone |
  | `VERB_FLOOR` (anchor → "say again" vs brain) | 0.6 | bench commands anchored 404/416 (baseline 398); chatter 27/29; tank/change/range ask (U6) |
  | `LIKELY_COMMAND_WORD_FLOOR` | 0.52 | trucks 0.50 out, range 0.56 in |
  | `ONE_WORD_PHRASE_FLOOR` (template pick) | 0.7 | "save" 0.67 vs "say again" offered nothing |
  | `DIGIT_SOUND_FLOOR` / margin | 0.8 / 0.1 | digit tests |
  | `IRSA_SOUND_FLOOR` / margin | 0.75 / 0.1 | IRSA tests ("kebec" 0.80) |
  | `HOUR_GUESS_FLOOR` / margin | 0.8 / 0.1 | as a digit: "blorp" 0.61 four was guessed; margin 0.02 guessed from "and o clock" |

- **Spelling folds stay:** `_OCLOCK_VARIANTS` (apostrophe forms) and `_COMPASS_JOINS` ("north
  west") are text spellings the exact steps need, not hearing errors. `_BARE_WORD_ALIASES`
  ("alright" → bare "right") stays: by sound "sight" 0.82, "light"/"night" 0.85 are nearer "right"
  than "alright" 0.80, so a sound rule would make them act.

## Stages

1. `phonetics` module: pronunciation + distance; tests = AA-B11 ruling table and the near-miss bar
   (candle task, stop what act; tank/range/change ask (U6); trucks two o'clock, be careful,
   silence is golden do not).
2. Value slots: digits, letters, clock hours through it; drop their tables.
3. Words: fixed/word-set step, command-word bar, sound phrase step, template pick; drop
   `sound_key`, `consonant_skeleton`, variant tables.
4. Bench and close.

## Findings (self-review)

- Ruling table: "Scan vest" → scan west ✓; "This record." → disregard ✓; "speed two two show" →
  "say again speed" ("show" 0.58 zero vs 0.59 four); "scan bearing through seven zero" → say again
  ("through" is three by sound, 0.83, 370 invalid; never a guessed bearing). Both kept (U8).
- "ex ray" read as echo: CMU lacks "xray", and the letter rules said an opening x as z. Fixed by a
  general rule (opening x before a consonant, or alone, is said "eks"); "ex" alone now asks.
- The sound step's score passed 1 when stretches credited for every word they span ran both ways
  (1.19, above the exact hearing); it now divides by the credited words too.
- The clock-hour guess had no floor: any word became the nearest hour ("blorp" → four o'clock
  offered to the brain). It now needs the digit floor.
- "and develop a clock" (the BL-B171 worked case) → "say again clock": "develop" is 0.66 twelve vs
  0.63 seven, inside the hour margin (U7).
- "mark snail bravo victor two nine" ("set" not heard) is offered, not acted: it acted only because
  "snail" sounded 0.53 like "set" (user bar: no command word, no action).
- Open, not changed: "I have to go" → `i_have_controls` (two of three words exact; already so
  before this branch); "the regard" → `report_all` (filler "the" is stripped before the rule step,
  and "regard" alone sounds 0.77 like "report"; "the regard" is 0.79 "disregard").

## Verify

`tools/phrase_bench.py` (D_tiered, small.en) on `bl17-stage3c` and `raw`: zero new WRONG against
137/5 and 215/7; ruling table as tests; full audio-adapter checks; command map unchanged.

**Result (2026-12-22, self-review):** whisper bench, D_tiered, small.en, transcripts identical to
baseline, re-matched after the self-review fixes: `bl17-stage3c` 142 ok / 18 miss / 4 WRONG
(baseline 137/22/5), `raw` 218/30/4 (215/30/7); no clip newly WRONG. Gains: "Scan vest" ×2 → scan west,
"scanner hit" → scan ahead, "speed" no longer acted as a wrong command; `alt_one_five_zero_3` and
`hold_alt_*` are the retired "alt" wording. audio-adapter: ruff clean, mypy strict clean on
`src`/`tools` (tests at baseline 23 pre-existing errors), pytest 1029 passed, 2 skipped.

## Decisions Requiring User Input

| U | Decision |
|---|---|
| U1 | Pronunciation: CMU Pronouncing Dictionary (BSD) + letter-to-sound rules for unknown words. Answered 2026-12-21 |
| U2 | Accent costs as feature classes, as listed. Answered 2026-12-21 |
| U3 | Scope: every word comparison, all floors re-set. Answered 2026-12-21 |
| U4 | Subset holds expected words only; common English words only if shown necessary. Answered 2026-12-22 |
| U5 | Build so it can become its own module later without much work (other projects). Answered 2026-12-22 |
| U6 | Near-miss bar: accept the sound verdict. tank/range/change sound nearer target/launch/cancel than scan, so they ask ("say again") instead of scanning; no spelling ratio kept ("range two o'clock" still acts on its exact "two o'clock"). Answered 2026-12-22 |
| U7 | "and develop a clock" → "say again clock" (sound verdict; earlier twelve o'clock ruling replaced). Answered 2026-12-22 |
| U8 | "speed two two show" → "say again speed", "scan bearing through seven zero" → "say again" (sound verdict; earlier ~220 / "two" rulings replaced). Answered 2026-12-22 |
