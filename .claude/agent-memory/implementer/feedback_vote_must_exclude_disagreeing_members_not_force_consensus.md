---
name: feedback_vote_must_exclude_disagreeing_members_not_force_consensus
description: a cluster-vote over several independent readings of one position must exclude a member whose own reading disagrees with the winner, not pin it to the winner anyway -- a tied/bimodal group otherwise silently corrupts the losing side
metadata:
  type: feedback
---

`paper_sheets.resolve_corners` (U20 correction 4, `plans/hq-chart-layers/plan.md`) groups cells
sharing one paper sheet at a vertex and votes one `(x, y)` position for the whole group
(`_vote`, largest cluster, median). First version applied that voted position to *every* member
of the group unconditionally. On the real Syria 32m survey, one vertex had a genuine, deliberately
**not** seam-flagged jog (the user's own override, found independently in the clicks history) that
produced a tied 2-2 split in the raw reads — `_vote` broke the tie arbitrarily, and the *losing*
pair got pinned to a position ~20px from their own reading and from their own real trace samples.
Downstream, the single-scalar-bow Coons patch (`fit_cells`) had to swing hard to reach that pinned,
wrong-for-them corner, turning several otherwise-`good` cells `bad`.

**Fix**: after voting, exclude any member from the result whose own reading disagrees with the
winner beyond the same cluster tolerance (`CORNER_VOTE_CLUSTER_PX`) used to form the winning
cluster — that member falls through to its own, unaffected fallback (here, `_cell_corners`'s own
chord intersection), same treatment as a member with no reading at all. A member with *no* reading
on an axis still takes the group's vote (nothing of its own to disagree with) — only an actively
disagreeing reading is excluded.

**How to apply**: any time a "pick the group's consensus" step feeds a hard, pinned value into a
downstream fit (not just averaged/blended), check whether every member of the winning group
actually agrees with the vote on its own axis-by-axis terms, not just whether it was *counted* in
forming the cluster. Grouping logic (seam/non-seam here) can correctly join cells that still
disagree for a real, known reason (a jog the user chose not to call a seam) — the vote step must
not then silently paper over that by forcing one winner onto everyone. Verify with an isolated
before/after A/B harness against the real data (`.claude/agent-memory/debugger/
feedback_isolated_before_after_harness_caught_two_unsafe_fixes.md`) — this exact bug was invisible
in unit tests built from a hand-picked "already agreeing" fixture and only surfaced once reproduced
against the real survey's own clicks.

Related, same subproject, different mechanism: `project_hq_chart_layers_teal_grid_corner_unreliable.md`
(a locator's own fit residual is a cheap tell that it found the wrong thing).
