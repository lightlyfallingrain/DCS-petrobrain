---
name: plans-own-test-list-is-a-checklist-not-a-log-entry
description: when a plan's Implementation Plan section names specific test cases per stage, diff each one against the actual test file before trusting the implementation log's "covered by Stage N/M's unit tests" claim
metadata:
  type: feedback
---

A plan that writes out concrete test cases under a stage ("a bad pattern at index 1 rejects the
whole rule with that pattern's own index named", "the two-pattern proof case ... confirming
neither of a rule's own patterns disables the other") is handing the Reviewer a checklist, not
background prose. On BL-17's multi-pattern stage (`plans/speech-rules/plan-multi-pattern.md`
D21-D24), the implementation log asserted "the mechanism ships proven ... by Stage 2/3's own unit
tests" — but grepping the actual diff showed the new tests covered only `generate_samples`' union
and a bare "accepted" check, never a case built to collide if the tie-break or self-comparison
exclusion were wrong. The central behavioural guarantee of the whole stage (two patterns of one
rule never disable each other) had zero test that would fail if it broke.

**Why:** a plan's own test-impact list is specific because the Architect already thought through
which case would actually exercise the new logic path — a vaguer "add tests for the new feature"
would not have named "declaration-order tie-break" or "index of the bad pattern." Treating it as
narrative rather than a per-item checklist is how a real coverage gap survives past the
implementation log's own confident claim.

**How to apply:** whenever a plan's stage description lists named test cases, grep the diff for
each one by name/behaviour before writing the Verdict — not just whether *a* test with a similar
name exists, but whether it would actually fail if the guarantee it names were violated. A test
that only asserts acceptance (`200`, no rejection) of a multi-pattern rule is not a proof that the
rule's own patterns don't collide with each other unless the patterns given are shaped to collide
if the guarantee were wrong.
