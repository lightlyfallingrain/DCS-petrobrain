---
name: ledger-misses-settled-decisions
description: accepted-items-ledger.sh reports "nothing accepted" for plans that record answers as "settled" instead of **Answered -- read the decisions section by hand
metadata:
  type: project
---

`.claude/scripts/accepted-items-ledger.sh plans/kneeboard-sync` printed *"decisions U1 U2 not yet
answered (no **Answered line) -- nothing accepted to check"* although U1, U2 and U3 were all
settled with the user's verbatim words. The plan records answers as `**U1 — settled: ...**` /
`**Settled 2026-12-15, user: ...**`, which the script does not recognise (MI-10 review,
2026-12-15). A silent "nothing to check" there is a false negative, not an empty ledger.

**Why:** the ledger check exists because a Reviewer once approved work with an accepted U-item
unbuilt (BR-2 U4); a script that quietly finds nothing reopens exactly that gap.

**How to apply:** when the ledger says "not yet answered", grep the plan for `settled`/`Settled`
and the `U<n>` ids before believing it, and say in the review that the ledger was read by hand.
Fixing the script to accept "settled" would be the durable cure (not done here).
