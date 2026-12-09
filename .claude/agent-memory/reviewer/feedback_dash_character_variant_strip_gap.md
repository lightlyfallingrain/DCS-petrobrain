---
name: dash-character-variant-strip-gap
description: Em dash vs en dash vs hyphen — a strip/split set written for one dash character silently misses model-generated text using another; caught only by replaying the real stored reading named in feedback, not by its screenshot text
metadata:
  type: feedback
---

On `feature/mi-brief-comms-format` round 5 (mission-interpreter, 2026-12-09), `_navaid_item`'s new
trailing-separator strip was `name.strip(" -–:,")` — ASCII hyphen and en dash (U+2013, "–"). The
real stored reading the feedback doc names (`861952c3cc41...`) writes **em** dash (U+2014, "—")
before the frequency, so every navaid name kept a trailing dash: `"NDB Al Hanadi —"`.

**Why this was easy to miss:** the feedback doc's quoted screenshot text used a different shape
again (colon-after-frequency, hyphen-separated) than what the stored `understanding.json` holds
*now* — the model (Ollama) is non-deterministic across reruns, so the text that triggered the bug
report and the text sitting on disk when reviewing it are not the same string. Reading the
feedback doc's quote and reading `implementation.md`'s replay output both looked consistent; only
replaying the *current* stored file surfaced the mismatch. `_COMMS_SEGMENT_SEP_RE` (pre-existing,
line 72) has the identical gap — `" [-–] "`, no em dash — and the same mission's comms lines use
commas + em dash as separators, so they still fall back to the full-text path for an unrelated
reason.

**How to apply:** when a fix narrows or widens a parse rule around a specific punctuation shape
(dash, quote style, ellipsis), check every *variant* of that character class the model is known to
produce (hyphen `-`, en dash `–` U+2013, em dash `—` U+2014 at minimum — Ollama/LLM output uses all
three depending on phrasing), not just the one in the bug report's quoted example. And always
re-fetch the *current* stored reading named in a feedback doc before replaying it — don't assume
the screenshot's exact text is still what's on disk, since the model regenerates non-deterministically
on rebuild. See [[feedback_replay_named_missions_caught_regressions]] for the sibling lesson this
extends (replay the named mission, not the implementer's own quoted output).
