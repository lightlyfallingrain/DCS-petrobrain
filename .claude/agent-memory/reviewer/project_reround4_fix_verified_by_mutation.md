---
name: reround4-fix-verified-by-mutation
description: Confirms "verify by mutation, per entry" worked on a required-fix re-review (mi-brief-comms-format, commit 683a3162) -- mixed loadout and synthetic multi-candidate comms line, not just the implementer's own new tests
metadata:
  type: project
---

On the mi-brief-comms-format re-review (2026-12-09, `10db91ec..683a3162`), the implementer's two
required fixes from `review-round4.md` (wingtip-only `(pylons )` suffix; sole-candidate "call sign"
landing in purpose) were checked by probing beyond the implementer's own new tests, not just by
reading the diff:

- `loadout_display_items(['<CLEAN>', 'S-8OFP2'], [1, 2], 'Mi-24P')` -- a **mixed** loadout where one
  item is wingtip-only (empty mapped set) and the other is a normal mapped item on the same call --
  confirmed the guard is scoped per-item, not a blanket suppression that would also swallow the
  mapped item's own pylon number.
- A synthetic 3-candidate comms line (callsign + unlabeled note + `"for "`-prefixed segment) --
  confirmed the multi-candidate "for " logic still runs correctly on the list *after* callsign
  segments are filtered out, and still folds the remaining non-"for" candidate into the name in
  order.
- A callsign-only candidate with no frequency match -- confirmed the "no frequency -> `None`"
  contract is unaffected by the new callsign-filtering step.

Both the stored CSAR and Springfield missions were also replayed directly (not reading
`implementation.md`'s own figures on trust) and matched exactly.

**Why this is worth keeping**: both required fixes turned out correct and narrowly scoped on first
re-review -- no second round of fixes needed. The mutation probes beyond the given test cases is
what gave confidence the fix wasn't merely passing the one case it was written against (same risk
class as [[feedback_replay_named_missions_caught_regressions]], which is how these two defects were
found in the first place). Keep probing one step past the new test's own inputs on any narrow
"classify by content" or "guard an empty case" fix, even when the fix looks obviously right.
