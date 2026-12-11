---
name: comment-prune-citation-check-worked
description: Comment-pruning check caught a real dropped required-fix citation on mi-brief-comms-format (2026-12-08) -- confirms the "durable line" step is worth running every time, not just when a block looks suspicious
metadata:
  type: project
---

On `feature/mi-brief-comms-format` (mission-interpreter), the Implementer rewrote
`_FREQUENCY_RE`'s comment when widening the regex to match whole-number frequencies. The old
comment carried a dated citation with a verbatim quote: `(required fix,
plans/mi-brief-prose/plan.md's review-stages4-6.md: "channel numbers on the page come from code,
not the model")`. The rewritten comment explained the new mechanism well but dropped that citation
entirely -- confirmed by `grep -rn "channel numbers on the page come from code" src/` returning
nothing anywhere in the subproject.

**Why this one was easy to miss on a skim:** the new comment is *better* prose about the mechanism
(explains the lookahead, gives worked examples) -- it reads as a strict improvement, not a
deletion, unless the old and new text are diffed line-by-line for citations specifically.
Elsewhere in the same diff the implementer correctly preserved the sibling "file over prose" /
`review-stages4-6.md` citation by relocating it onto the renamed `_comms_item_fallback` -- so the
pattern of "citations get carried forward" was followed almost everywhere, making the one spot it
wasn't easier to read past.

**Why:** `.claude/agents/reviewer.md`'s "Checking a pruned comment block" step 1 (durable lines:
dates, verbatim quotes, measurements with their source) exists exactly for this -- a comment that
reads as strictly better can still have silently dropped the one line that was the project's
record, not commentary.

**How to apply:** when a `#:`/docstring block is rewritten (not just trimmed), diff old vs new
specifically for `(required fix, ...)` / `(user direction, ...)` / dated citations before judging
the rewrite on how well it explains the *current* mechanism. A comment that explains the code
better is not evidence the citation survived -- grep for the exact quoted phrase across the
subproject to confirm, the way `grep -rn "channel numbers on the page come from code" src/`
settled it here.
