---
name: tools-scripts-exempt-from-checks-not-from-the-grep
description: a tools/ script exempt from mandated ruff/mypy/pytest can still be a broken call site after a rename -- grep it explicitly, since the checks that run won't catch it
metadata:
  type: feedback
---

`audio-adapter/CLAUDE.md` (and `world-model`'s equivalent) exempt certain `tools/` scripts
(`stt_bench.py`, `phrase_bench.py`) from the subproject's mandated `ruff`/`mypy`/`pytest` commands
— "checked individually," same posture a live-process entrypoint gets. On BL-17's multi-pattern
stage, `RuleSet.ids_and_patterns()` was renamed to `ids_and_pattern_lists()` and `compile_rules`'s
signature changed shape (D25). `audio-adapter/tools/phrase_bench.py` still called the old method
name and passed the old tuple shape — a real, immediate `AttributeError` if run — and nothing in
the review's own checks (`ruff check`, `mypy --strict`, `fast-tests.sh`) touched it, because none
of them run against `tools/` in this subproject.

**Why:** the exemption from mandated checks is about not needing a live binary/corpus to validate
the tool's *logic*, not about the tool being outside the rename's blast radius. A grep-based
"every call site" sweep (the kind `implementer.md`'s own memory already recommends for a
type/constructor-shape change) has to include `tools/`, `research/`'s embedded shell snippets, and
any other script outside `src`/`tests` explicitly — the usual checks give false reassurance here
because they silently don't look.

**How to apply:** when a rename or signature change lands, grep the *whole tree* (not just
`src`/`tests`) for the old name before trusting "mypy/ruff/tests pass" as proof of a complete
rename. `tools/`, `run-scripts/`, and docstring-embedded shell commands are the recurring blind
spot — `grep -rln "<old_name>" .` costs nothing and catches exactly this.
