---
name: docstring-cites-nonexistent-regex-name
description: when a function is rewritten around new regex constants, grep every backticked symbol name in its own docstring against the file -- a prose description can cite an old/renamed/never-created name even when every actual regex constant is correctly used and cleaned up
metadata:
  type: feedback
---

Round 6 of `mi-brief-comms-format` (`pilot_brief_page.py`'s `_split_comms_line`, 2026-12-09):
the dead-regex-constant check (grep every `_COMMS_*`/`_MODEL_*` constant, confirm each is used
>=1 time outside its own assignment) passed clean -- the old separator-based regexes were fully
removed, no dangling unused constants. But the function's own new docstring still said "split on
top-level separators (`` `_COMMS_NAME_SEP_RE` ``, outside parentheses)" -- a name that was never
defined anywhere in the file, in this diff or any earlier one. The real split is
`_comms_name_side`'s two-pass walk over `_COMMS_DASH_SEP_RE` then `_COMMS_COMMA_SEP_RE`.

**Why the constant-usage grep missed it**: that check greps for each *defined* constant's name
and confirms it's used -- it can't catch a docstring inventing a name that was never defined at
all, only one that's defined-but-unused. The two checks are complementary, not redundant: run
both when a function with several regex constants is rewritten.

**How to apply**: when reviewing a rewrite that touches a function's regex constants, also grep
every backticked `` `_SOMETHING_RE` ``-shaped token inside that function's own docstring/comments
against the file's actual constant names. A prose description that was updated by hand (not
generated) is exactly where this slips in -- the author remembers *what* the new split does but
writes the wrong/old name for *which* constant does it.

Severity was low here (pure documentation, no behaviour impact) -- APPROVED WITH MINOR FIXES, not
NEEDS REVISION -- but it directly misleads the next reader of the one function in the diff that
got substantially restructured, which is the highest-cost place for a wrong pointer to live.

See [[project_reround4_fix_verified_by_mutation]] and [[project_comment_prune_citation_check_worked]]
for the sibling comment/citation-accuracy checks this same review ran.
