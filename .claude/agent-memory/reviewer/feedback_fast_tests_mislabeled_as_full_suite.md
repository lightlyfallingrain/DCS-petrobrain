---
name: fast-tests-mislabeled-as-full-suite
description: implementation.md called fast-tests.sh's output "pytest full suite" -- it was the fast/targeted subset; always run --full yourself to check
metadata:
  type: feedback
---

On BL-B123 (seats), `implementation.md`'s "Checks" section read: *"pytest full suite
(`.claude/scripts/fast-tests.sh body-layer`, parallel via xdist): 3854 passed, 4 xfailed."* That
command, **without** `--full`, is explicitly the fast/targeted set per the script's own header
("smoke plus the tests that touch the changed files... slow skipped") -- not the full suite.
Running `.claude/scripts/fast-tests.sh --full body-layer` on the same tip gave 4163 passed, 4
xfailed -- 309 tests more than the number the log called "full."

**Why this matters:** `implementation.md` is this project's decision log. A reader (including a
future DoD pass or another reviewer skimming the log instead of re-running checks) could
reasonably conclude the full suite already ran and passed at 3854, when the real full-suite number
is different. The gap is easy to miss because 3854 vs. 4163 both "look like a lot of tests" and
both say "passed, 4 xfailed" -- the xfailed count matching made the smaller number look complete.

**How to apply:** The Reviewer checklist already says to run `fast-tests.sh <subproject>` yourself
rather than trust the Implementer's log -- this is the concrete case where that habit caught a real
discrepancy. When implementation.md calls a command's output "the full suite," don't take the
label at face value: check whether `--full` was actually passed. If it wasn't, the number is the
fast/targeted subset by definition, however large it looks, and the log needs correcting even
though every individual check (ruff, mypy, the actual tests) still passes — this is a decision-log
accuracy defect, not a functional one, so it is a Required Fix of the "correct the record" kind
rather than a "something is broken" kind.

See [[fresh-seat-read-vs-stale-poll-pattern]] for the same branch's good catch (the implementer's
own correctly-fixed discrepancy) as a contrast — not every per-poll mismatch is a defect; this one
specifically was a documentation-only issue.
