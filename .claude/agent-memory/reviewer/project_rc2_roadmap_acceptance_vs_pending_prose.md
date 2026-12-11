---
name: rc2-roadmap-acceptance-vs-pending-prose
description: RC-2.md closed/accepted header coexists with stale "Live acceptance PENDING #needs-flight" prose left from before the acceptance commit — watch for this pattern on any entry closed mid-fix-round
metadata:
  type: project
---

`raster-chart-viewer/ROADMAP/RC-2.md`, at the `17ee2006` fix round (re-review of
`fix/rc2-multitouch-dot`): the entry's top block says `#status/done` and "**Accepted and closed
2026-12-08 by the user:** *'RC-2 PASS'*", but prose further down in the same entry — unchanged
since before the acceptance commit `37f2477b` — still reads "**Live acceptance: PENDING (live),
`#needs-flight`.**" plus acceptance-card instructions written for the pre-acceptance state.

**Why:** `37f2477b` ("RC-2 accepted by the user and closed") only edited the entry's top
status/acceptance block; it never touched or retired the older PENDING paragraph that sits below
it in the same file. Nobody noticed because the two blocks are far enough apart in the file to
read independently on a skim, and the fix round after it only added new lines near the PENDING
paragraph (making it look current) without touching the top block that says closed.

**How to apply:** when reviewing a roadmap entry that was accepted/closed mid-fix-round (acceptance
commit, then more fix commits on the same entry), read the *whole* entry top to bottom, not just
the lines the current diff touches — an acceptance commit closing the top block does not guarantee
it retired every "pending/needs-flight" paragraph lower in the same file. Flag the contradiction as
a cleanup note even when it predates the round under review and is not itself a blocker.

See [[retro-review-reading-whole-file]] if that name exists — this is the same "read the whole
entry, not the diff" lesson as elsewhere in this role's checklist (ledger script only proves
mention, not resolution).
