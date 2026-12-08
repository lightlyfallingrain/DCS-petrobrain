---
name: cleaning-test-literal-can-smuggle-the-cleaned-value-through
description: a test asserting "whitespace/duplicates get cleaned" can pass even with the cleaning code reverted, if the literal's last token happens to already equal the cleaned form -- mutate it, don't just read it
metadata:
  type: feedback
---

Found reviewing WM-M11 Stage 3's security fix commit `076325193c86` (`world-model/src/api/
server.py` `_parse_kinds`, required fix 2 -- bound/validate `/find_place_by_name`'s `kinds=`).

`test_find_place_by_name_kinds_whitespace_and_duplicates_cleaned` sends
`kinds=" named_place , named_place ,named_place"` (URL-encoded) and asserts the match still
works, intending to prove stripping/dedup. Reverting `_parse_kinds` back to the pre-fix
`kinds_param.split(",")` with no strip/dedup/cap and rerunning: this test **still passes**. Why:
splitting that literal on `","` yields `[" named_place ", " named_place ", "named_place"]` -- the
*third* token has no surrounding whitespace in the literal itself, so it already equals the exact
stored `kind` value, and SQL's `kind IN (?,?,?)` matches on any element of the list. The test
exercises "does whitespace/duplication break matching" (answer: no, by accident), not "does the
cleaning code run" -- it would pass against an implementation that does zero cleaning.

The other three new tests in the same diff are not weak this way: `test_find_place_by_name_
too_many_distinct_kinds_returns_400` (50 synthetic kinds -> 400) and `test_find_place_by_name_
empty_token_flood_handled_without_exception` (33,000 empty tokens -> 200, not a crash/500) both
went red under the same revert, so the required-fix coverage itself is real; only the
cleaning-cosmetics test was vacuous.

**How to apply:** when a test's purpose is "a transform (strip/dedup/normalize) was applied to
input X", do not trust that a literal containing whitespace/duplicates proves the transform ran --
construct the literal so that *every* token would fail to match without the transform (e.g. make
every comma-separated token have leading/trailing whitespace or be a case variant, not just some
of them), or mutate the transform away and rerun as done here. This is a narrower case of
[[feedback_every_guard_entry_needs_a_failing_counterfactual]] applied to a single test rather than
a guard set.
