---
name: feedback_run_card_phrases_through_real_rules
description: Before publishing a voice-command flight card, run every phrase on it through the real matcher with the shipped rule files -- BL-B166's card found a defect four review rounds missed
metadata:
  type: feedback
---

For a card whose blocks are spoken commands, the "command" to verify is each phrase: run it
through `command_matcher.match_transcript` with the shipped `body-layer/config/rules/*.lua`
compiled (read as text from the audio-adapter side), and compare to the card's EXPECT line.
BL-B166, 2026-12-17: unit tests used hand-copied rule subsets; the real set has
`turn <left|right> [<degrees>]` beside `<turn|fly> heading <h>`, and "turn heading banana" tied
between them -- no "say again heading" -- caught only by this run, after four review rounds.

**Why:** fixture rule sets omit the neighbours that cause collisions; the card is the first place
the full set meets the exact words the pilot will say.

**How to apply:** script the card's phrases against the real rules before publishing; a mismatch
is a defect back to Implementer, not a card edit.
