---
name: project_wordset_fuzz_floor_too_loose_for_values
description: audio-adapter word-sets fuzz at the shared 0.5 floor -- loose enough to set a wrong IRSA letter ("five"->mike, "bearing"->tango); measured BL-B166
metadata:
  type: project
---

`rule_patterns._resolve_word_set` fuzzes a heard word against a word-set's alternatives at
`_WORD_REPAIR_FLOOR` (0.5). For value word-sets (IRSA letters, `mark|waypoint`) that is loose:
measured 2026-12-17, "five" scored 0.5 against "mike" (a snail letter set from a digit), and
"bearing" 0.5 against "tango". BL-B166 fixed the first (a digit is never fuzzed into a word-set)
and holds repairs/continuations to `REPAIR_WORD_FLOOR` 0.75; the exact-match path still uses 0.5
for non-digit words.

**Why:** values must never be guessed (BL-B166 E4); a 0.5 char ratio between two 4-5 letter words
is roughly "shares two letters".

**How to apply:** before relying on a word-set to carry a *value*, measure the worst plausible
mis-hearing against every alternative; prefer a stricter floor for value sets than for directive
sets ("left|right" has its own near-tie guard).
