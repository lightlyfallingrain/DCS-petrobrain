---
name: stale-docstring-in-same-function-restructured
description: when a branch (callsigns-present) is added inside a function whose own docstring already walked through "the" behaviour, the docstring's prose for the now-superseded branch is easy to leave unedited even though the new code sits a few lines below it
metadata:
  type: feedback
---

Round 9 of `mi-brief-comms-format` (`pilot_brief_page.py`'s `_split_comms_line`, 2026-12-09, commit
60d0a510): the commit changed what happens when a call sign is present — the call sign alone
becomes `name`, the description moves to `purpose` via the new `_what_for`. `_split_comms_line`'s
own docstring still said *"...the first piece the name and the rest -- e.g. 'call sign Baikal' --
folded into it in parentheses"*, describing the pre-commit behaviour, a few lines above the new
`if callsigns:` branch in the same function body. `_comms_name_side`'s own docstring (the function
whose return type changed from `str | None` to `tuple[str, list[str]] | None`) *was* correctly
updated — only the caller's higher-level prose narrating "what happens" was missed.

**Why this is the same failure class as [[feedback_docstring_cites_nonexistent_regex_name]]
(round 6, same branch)**: both are a docstring that narrates behaviour in prose, sitting next to
code that changed, where mypy/ruff/tests have nothing to say about English sentences. The earlier
one was a dangling name reference; this one is a stale account of control flow. Together they
suggest this function (`_split_comms_line` / `_comms_name_side`) is a recurring spot for this
project because it has unusually long narrative docstrings for what is otherwise a small function,
and successive feedback rounds keep adding branches to it without a full docstring rewrite each
time.

**How to apply**: when a diff adds a conditional branch inside a function that already has a
"walkthrough" style docstring (narrates the steps in prose, not just params/return), re-read the
*whole* docstring against the *whole* new function body, not just the lines touched — the
docstring's account of the branch that now has a sibling is exactly where staleness hides, because
the new branch's own comment (right there, correct) reads as "the docstring must be fine too."
Severity: minor / APPROVED WITH MINOR FIXES, same as the round-6 case — doc-only, no behaviour
risk, but it misleads the next reader of the single most-restructured function in the diff.
